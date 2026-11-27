# Run integrity lab for Trigger.dev v4: orphaned QUEUED runs and broken schedule chains

Independent engineering lab by Amy Villa. **Not affiliated with or endorsed by Trigger.dev.** It cites public issues and status updates by link; the reporters and maintainers did that work, and this repository does not claim to have discovered any of it. The goal is the fix side: reconciliation, safe repair and regression tests.

> **This is a model, not Trigger.dev's product.** The code here re-creates the failure path *as it is described in the public sources below*, plus a read-only reconciler and a guarded alternative. Nothing in this repository was run against Trigger.dev's code, service, API or infrastructure. Numbers below are measurements of this model, not of Trigger.dev.

## The problem (public sources, checked 27 Nov 2026)

| What the source describes | Source | Date (UTC) | Status on 27 Nov 2026 |
|---|---|---|---|
| #5106 Dead-lettered run left QUEUED with no failure | [link](https://github.com/triggerdotdev/trigger.dev/issues/5106) | 2026-11-10 | OPEN (reopened) |
| #5120 ~35 s Postgres outage permanently stopped 8 of 123 cron schedules (self-hosted v4.8.3) | [link](https://github.com/triggerdotdev/trigger.dev/issues/5120) | 2026-11-12 | OPEN |
| #5148 Run replication never reconnects when the Postgres stream stalls | [link](https://github.com/triggerdotdev/trigger.dev/issues/5148) | 2026-11-22 | OPEN |
| #5110 Explicit runIds bulk cancel silently excluded runs older than 7 days | [link](https://github.com/triggerdotdev/trigger.dev/issues/5110) | 2026-11-10 | CLOSED (completed 2026-11-23) |
| v4.8.8 changelog: remote MCP can create bulk actions that cancel or replay many runs; "you approve every bulk action before it executes" | [link](https://trigger.dev/changelog/v4-8-8) | 2026-11-20 | Shipped |
| v4.8.9 changelog: bulk replay can choose version and environment; per-schedule page with Upcoming tab | [link](https://trigger.dev/changelog/v4-8-9) | 2026-11-23 | Shipped |

Work that was accepted can stop silently. A run whose queue message is dead-lettered stays QUEUED with no failure (#5106). A short database outage breaks a schedule's tick chain for good, because the next tick is registered only at the end of a successful handler and the job dead-letters after 5 retries (#5120). Neither shows up as a failure in the dashboard.

## What this lab models
A model of the two code paths quoted in #5106 and #5120: the dequeue-recovery branch that drops `nackMessage()`'s `false`, and a schedule engine that registers the next tick only after a successful handler with 5 exponential-backoff retries. A read-only reconciler sorts runs/schedules into buckets; a repair plan uses the shared approval module.

Approach, in three parts (the same pattern as the [Inngest Run Integrity Auditor](https://github.com/Amyvdev1/inngest-run-integrity-audit)):
1. **Reproduce** the described failure deterministically (seeded, no network beyond 127.0.0.1).
2. **Reconcile** read-only: compare what was accepted or promised with what actually happened, and sort every item into named buckets.
3. **Repair safely** where it applies: a deduplicated plan pinned to a SHA-256 digest, approved by someone other than the proposer, with an expiry, and idempotent when applied again.

## Run it
Requirements: Python 3.10 or newer. Standard library only; nothing to install. No credentials, accounts or containers.

```bash
python3 -m unittest -v && python3 run_lab.py
```
Outputs land in `results/` (`test-output.txt`, `run-output.txt`, `measurements.json`). The committed copies are from the run on 27 Nov 2026.

## Measured results (this model, 27 Nov 2026)
- 11/11 tests pass (6 lab tests incl. 2 negative, 5 approval negative tests).
- #5106 model, 200 runs on the reported branch: 200 dead-lettered, 200 left QUEUED with no deliverable message (all flagged `Q_orphaned_queued`); with the result handled: 0 left QUEUED, 200 marked SYSTEM_FAILURE.
- #5120 model, 123 every-minute schedules x 30 trials per outage length: 10 s outage 0 broken; 20 s mean 0.8; 35 s mean 27.8 (range 20-37); 60 s mean 77.5; 120 s all 123. Patched ordering: 0 broken at every length. Reconciler found every broken chain with 0 false positives in all 150 trials.
- Repair plan for one 35 s trial: 27 broken schedules; plan applied 3 times executed 27 re-registrations (once each).

## Tests, including negative tests
11 tests in total. Negative tests (things that must **not** be flagged, or must be refused):
- `test_approval.py`: test_self_approval_refused
- `test_approval.py`: test_tampered_plan_refused
- `test_approval.py`: test_expired_approval_refused
- `test_approval.py`: test_reapply_is_noop
- `test_lab.py`: test_negative_live_queued_run_not_flagged
- `test_lab.py`: test_negative_healthy_schedule_not_overdue

## NOT TESTED
- Not run against Trigger.dev code or a self-hosted v4 instance.
- Backoff jitter is an approximation of the redis-worker defaults described in #5120; the model breaks more schedules at 35 s (mean 27.8) than the 8 of 123 the reporter saw, so the count is not a prediction, only the shape (outage length vs. retry window).
- #5148 (replication stall) is not modelled.
- Not run against Trigger.dev's product, staging or production in any form.

## Related work
- [Inngest Run Integrity Auditor](https://github.com/Amyvdev1/inngest-run-integrity-audit): the same reconcile-and-safe-replay pattern, measured against a real self-hosted Inngest server ([case study](https://amy-villa-signal-gallery.vercel.app/projects/inngest-run-integrity-audit)).

## License
MIT. See `LICENSE`.
