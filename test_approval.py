import unittest, copy
from approval import build_plan, approve, apply, AppliedStore, ApprovalError


class ApprovalNegativeTests(unittest.TestCase):
    def setUp(self):
        self.items = [{"key": "a", "action": "repair"}, {"key": "b", "action": "repair"}, {"key": "a", "action": "repair"}]
        self.plan = build_plan(self.items, proposer="alice", kind="test", now=1000.0)

    def test_plan_dedupes_items(self):
        self.assertEqual([i["key"] for i in self.plan["body"]["items"]], ["a", "b"])

    def test_self_approval_refused(self):
        with self.assertRaises(ApprovalError):
            approve(self.plan, "alice", now=1000.0)

    def test_tampered_plan_refused(self):
        ap = approve(self.plan, "bob", now=1000.0)
        bad = copy.deepcopy(self.plan); bad["body"]["items"].append({"key": "c", "action": "repair"})
        with self.assertRaises(ApprovalError):
            apply(bad, ap, lambda it: None, AppliedStore(), now=1001.0)

    def test_expired_approval_refused(self):
        ap = approve(self.plan, "bob", ttl_s=60, now=1000.0)
        with self.assertRaises(ApprovalError):
            apply(self.plan, ap, lambda it: None, AppliedStore(), now=1061.0)

    def test_reapply_is_noop(self):
        ap = approve(self.plan, "bob", now=1000.0)
        calls, store = [], AppliedStore()
        for _ in range(3):
            apply(self.plan, ap, lambda it: calls.append(it["key"]), store, now=1001.0)
        self.assertEqual(calls, ["a", "b"])


if __name__ == "__main__":
    unittest.main()
