"""Runs the fault-injection model and writes results/measurements.json."""
import json, hashlib, time
from model import Run, RunQueue, dequeue_recovery, simulate_schedules
from reconcile import reconcile_runs, reconcile_schedules
from approval import build_plan, approve, apply, AppliedStore

res = {"generated_by": "run_lab.py", "seed_base": 5120}

# #5106: 200 runs whose run row can't be found during recovery (the 'find' branch).
for patched in (False, True):
    runs, q = [Run(f"run_{i}") for i in range(200)], RunQueue()
    for r in runs:
        q.live.add(r.id)
        for _ in range(5):
            if r.status != "QUEUED" or r.id not in q.live: break
            dequeue_recovery(r, q, branch="find", patched=patched)
    rep = reconcile_runs(runs, q)
    res[f"5106_{'patched' if patched else 'as_reported'}"] = {
        "runs": 200, "dead_lettered": len(q.dlq),
        "left_QUEUED_without_message": len(rep["Q_orphaned_queued"]),
        "marked_SYSTEM_FAILURE": sum(r.status == "SYSTEM_FAILURE" for r in runs)}

# #5120: 123 every-minute schedules, outages of several lengths, 30 trials each.
grid = {}
for outage in (10, 20, 35, 60, 120):
    broken_as, broken_p, detected, fp = [], [], [], 0
    for trial in range(30):
        seed = 5120 + trial * 7 + outage
        a = simulate_schedules(123, 300.0, outage, 1800.0, seed, patched=False)
        p = simulate_schedules(123, 300.0, outage, 1800.0, seed, patched=True)
        ra, rp = reconcile_schedules(a, now=1800.0), reconcile_schedules(p, now=1800.0)
        truth = {s.id for s in a if s.next_job_at is None}
        broken_as.append(len(truth)); broken_p.append(len(rp["S_broken_chain"]) + len(rp["S_overdue"]))
        detected.append(len(set(ra["S_broken_chain"]) & truth) == len(truth))
        fp += len((set(ra["S_broken_chain"]) | set(ra["S_overdue"])) - truth)
    grid[f"{outage}s"] = {"trials": 30, "schedules": 123,
                          "broken_as_reported_mean": round(sum(broken_as) / 30, 2),
                          "broken_as_reported_min_max": [min(broken_as), max(broken_as)],
                          "broken_patched_total": sum(broken_p),
                          "reconciler_found_all_broken": all(detected), "reconciler_false_positives": fp}
res["5120_outage_grid"] = grid

# Approval-bound repair: re-register next tick for broken schedules found in one trial.
a = simulate_schedules(123, 300.0, 35, 1800.0, 5120 + 35, patched=False)
broken = reconcile_schedules(a, now=1800.0)["S_broken_chain"]
plan = build_plan([{"key": b, "action": "register_next_tick"} for b in broken], "alice", "trigger-schedule-repair", now=0)
ap = approve(plan, "bob", now=0)
store, calls = AppliedStore(), []
for _ in range(3):
    apply(plan, ap, lambda it: calls.append(it["key"]), store, now=1)
res["repair_plan"] = {"broken_found": len(broken), "applies": 3, "repairs_executed": len(calls),
                      "digest": plan["digest"]}
json.dump(res, open("results/measurements.json", "w"), indent=2)
print(json.dumps(res, indent=2))
