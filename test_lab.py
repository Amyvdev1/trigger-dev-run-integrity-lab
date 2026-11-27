import unittest
from model import Run, RunQueue, dequeue_recovery, simulate_schedules, Schedule
from reconcile import reconcile_runs, reconcile_schedules


class Trigger5106(unittest.TestCase):
    def _exhaust(self, patched):
        r, q = Run("r1"), RunQueue(); q.live.add("r1")
        for _ in range(5):
            if r.status != "QUEUED" or "r1" not in q.live: break
            dequeue_recovery(r, q, "find", patched)
        return r, q

    def test_as_reported_leaves_orphan_and_reconciler_flags_it(self):
        r, q = self._exhaust(False)
        self.assertEqual(r.status, "QUEUED")
        self.assertEqual(reconcile_runs([r], q)["Q_orphaned_queued"], ["r1"])

    def test_patched_records_failure(self):
        r, q = self._exhaust(True)
        self.assertEqual(r.status, "SYSTEM_FAILURE")

    def test_negative_live_queued_run_not_flagged(self):
        r, q = Run("r2"), RunQueue(); q.live.add("r2")
        self.assertEqual(reconcile_runs([r], q)["Q_orphaned_queued"], [])


class Trigger5120(unittest.TestCase):
    def test_no_outage_no_broken(self):
        s = simulate_schedules(50, 0, 0, 900, 1, patched=False)
        self.assertEqual(reconcile_schedules(s, now=900)["S_broken_chain"], [])

    def test_long_outage_breaks_all_as_reported_but_not_patched(self):
        a = simulate_schedules(50, 100, 120, 900, 2, patched=False)
        p = simulate_schedules(50, 100, 120, 900, 2, patched=True)
        self.assertEqual(len(reconcile_schedules(a, now=900)["S_broken_chain"]), 50)
        self.assertEqual(reconcile_schedules(p, now=900)["S_broken_chain"], [])

    def test_negative_healthy_schedule_not_overdue(self):
        s = Schedule("x", 0, next_job_at=960, fired=[900.0])
        self.assertEqual(reconcile_schedules([s], now=930)["ok"], ["x"])


if __name__ == "__main__":
    unittest.main()
