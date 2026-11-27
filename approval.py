"""Approval-bound safe replay (shared pattern from the Inngest Run Integrity Auditor).

A plan lists exactly which repairs will run. It is bound to a SHA-256 digest of
its canonical JSON. A second person approves that digest; the approval expires;
apply() refuses tampered plans, self-approval and expired approvals, and records
every applied item so re-applying the same plan performs nothing new.
Standard library only.
"""
from __future__ import annotations
import hashlib, json, time
from dataclasses import dataclass, field


class ApprovalError(Exception):
    pass


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def build_plan(items: list[dict], proposer: str, kind: str, now: float | None = None) -> dict:
    # Deduplicate by item key, keep first occurrence, stable order.
    seen, uniq = set(), []
    for it in items:
        if it["key"] in seen:
            continue
        seen.add(it["key"]); uniq.append(it)
    body = {"kind": kind, "proposer": proposer, "created_at": round(now if now is not None else time.time(), 3), "items": uniq}
    return {"body": body, "digest": digest(body)}


def approve(plan: dict, approver: str, ttl_s: float = 900, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    if approver == plan["body"]["proposer"]:
        raise ApprovalError("self-approval refused: approver must differ from proposer")
    if digest(plan["body"]) != plan["digest"]:
        raise ApprovalError("plan digest mismatch: plan was modified after it was built")
    return {"digest": plan["digest"], "approver": approver, "expires_at": now + ttl_s}


@dataclass
class AppliedStore:
    done: set = field(default_factory=set)


def apply(plan: dict, approval: dict, executor, store: AppliedStore, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    if digest(plan["body"]) != plan["digest"]:
        raise ApprovalError("plan digest mismatch: plan was modified after approval")
    if approval["digest"] != plan["digest"]:
        raise ApprovalError("approval is for a different plan")
    if now > approval["expires_at"]:
        raise ApprovalError("approval expired")
    applied, skipped = [], []
    for it in plan["body"]["items"]:
        if it["key"] in store.done:
            skipped.append(it["key"]); continue
        executor(it)
        store.done.add(it["key"]); applied.append(it["key"])
    return {"applied": applied, "skipped_already_applied": skipped}
