"""Read-only reconciler: sorts run/schedule state into integrity buckets. Never mutates input."""
from __future__ import annotations


def reconcile_runs(runs, queue) -> dict:
    out = {"Q_orphaned_queued": [], "ok": []}
    for r in runs:
        if r.status == "QUEUED" and r.id not in queue.live:
            out["Q_orphaned_queued"].append(r.id)      # QUEUED, but no deliverable message exists
        else:
            out["ok"].append(r.id)
    return out


def reconcile_schedules(scheds, now: float, grace_s: float = 120.0) -> dict:
    """A schedule is broken when no tick job is registered, or its last fire is older than
    one period plus grace while the schedule is active."""
    out = {"S_broken_chain": [], "S_overdue": [], "ok": []}
    for s in scheds:
        last = s.fired[-1] if s.fired else None
        if s.next_job_at is None:
            out["S_broken_chain"].append(s.id)
        elif last is not None and now - last > 60.0 + grace_s:
            out["S_overdue"].append(s.id)
        else:
            out["ok"].append(s.id)
    return out
