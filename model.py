"""Model of two code paths described in public Trigger.dev issues (not the product itself).

#5106  DequeueSystem recovery: the second nackMessage() call drops its boolean result.
       When the message is dead-lettered (attempt >= maxAttempts) the run stays QUEUED
       with no failure recorded.
#5120  Schedule engine: the next cron tick is registered only at the end of a
       successful handler; the job retries 5 times with exponential backoff
       (factor 2, 1 s base, randomized) and then dead-letters, so an outage longer
       than the retry window breaks that schedule's chain for good.
Deterministic: every random draw comes from a seeded random.Random.
"""
from __future__ import annotations
import random
from dataclasses import dataclass, field

MAX_ATTEMPTS = 5


# ---------- #5106: dequeue recovery ----------
@dataclass
class Run:
    id: str
    status: str = "QUEUED"          # QUEUED | EXECUTING | SYSTEM_FAILURE | COMPLETED
    attempt: int = 0


@dataclass
class RunQueue:
    live: set = field(default_factory=set)   # message ids still deliverable
    dlq: set = field(default_factory=set)

    def nack(self, run: Run) -> bool:
        run.attempt += 1
        if run.attempt >= MAX_ATTEMPTS:
            self.live.discard(run.id); self.dlq.add(run.id)
            return False
        return True


def dequeue_recovery(run: Run, q: RunQueue, branch: str, patched: bool):
    """branch 'snapshot' handles the nack result; branch 'find' (as reported) drops it."""
    requeued = q.nack(run)
    if requeued is False and (branch == "snapshot" or patched):
        run.status = "SYSTEM_FAILURE"


# ---------- #5120: schedule chain ----------
@dataclass
class Schedule:
    id: str
    phase_s: float                   # offset of its tick inside the minute
    next_job_at: float | None = 0.0  # time of the registered next tick job (None = chain broken)
    fired: list = field(default_factory=list)


def retry_offsets(rng: random.Random) -> list[float]:
    """Attempt start times relative to the first attempt (redis-worker style backoff)."""
    t, out = 0.0, [0.0]
    for i in range(1, MAX_ATTEMPTS):
        t += (2 ** (i - 1)) * 1.0 * rng.uniform(1.0, 2.0)
        out.append(t)
    return out


def simulate_schedules(n: int, outage_start: float, outage_len: float, horizon_s: float,
                       seed: int, patched: bool) -> list[Schedule]:
    """Every-minute cron. A tick handler needs the DB. Patched = the next tick is registered
    before the DB-dependent work (or on the final failed attempt), so the chain survives."""
    rng = random.Random(seed)
    scheds = [Schedule(f"sched_{i:03d}", rng.uniform(0, 60)) for i in range(n)]
    for s in scheds:
        s.next_job_at = s.phase_s
        while s.next_job_at is not None and s.next_job_at < horizon_s:
            tick = s.next_job_at
            ok = False
            for off in retry_offsets(rng):
                t = tick + off
                if not (outage_start <= t < outage_start + outage_len):
                    ok = True; s.fired.append(t); break
            if ok or patched:
                s.next_job_at = tick + 60.0
            else:
                s.next_job_at = None           # dead-lettered: nothing registers the next tick
    return scheds
