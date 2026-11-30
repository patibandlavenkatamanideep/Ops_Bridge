"""Dispatch of approved operations with an attempt ledger and reconciliation.

Algorithm for one `dispatch_operation` job (delivery is at-least-once):

1. Terminal operations are left alone (duplicate delivery is a no-op).
2. Inspect prior attempts. An attempt still `started` within the lease window is
   in flight elsewhere → back off. An abandoned `started` attempt or an
   `ambiguous_failure` → RECONCILE before anything else.
3. Every NEW write needs current eligibility: on the first dispatch, on a retry after a
   definite failure, and after reconciliation proved an earlier write absent. Cancellation
   requested → cancelled_before_dispatch; otherwise re-validate (proposal still approved and
   current, approval unexpired, approver still authorized, evidence and policy unchanged,
   settings still resolve to the approved destination, the approved text is still what
   would be sent), failure → cancelled_before_dispatch. Recovering a write that may have landed (read-back,
   reconciliation) is not a new write and is not refused: it was authorized when made.
4. Before every NEW external write, also ask the purchasing system whether it still holds what
   was approved (`source_check.py`), outside any transaction; then admit again under the lock.
   Changed or unverifiable → cancelled_before_dispatch (`source_changed` / `source_unverified`)
   and the connector is never called.
5. Reconciliation by connector capability:
   - strong lookup: exactly one marker match → confirmed; none → safe to create;
     more than one → outcome_unknown (duplicates exist; human review);
   - idempotency keys (no lookup): re-sending with the same key is safe;
   - otherwise (or lookup failure / eventual consistency with no match):
     outcome_unknown + review_required. Never a blind re-create.
6. Commit a `started` attempt BEFORE the remote call; call outside any DB transaction;
   record the outcome; read back the created task before marking confirmed.
Every state change re-checks the job's fencing token so a stale worker cannot overwrite
the current lease holder's results.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from opsbridge.audit import events as audit
from opsbridge.canonical import canonical_json, digest
from opsbridge.connectors.source_contract import (
    PurchasingSource,
    SourceRecordInvalid,
    SourceUnavailable,
)
from opsbridge.connectors.tasks import (
    AmbiguousFailure,
    ConnectorUnavailable,
    DefiniteFailure,
    LookupUnavailable,
    NotAdmitted,
    RemoteTask,
    TaskConnector,
    TaskRequest,
)
from opsbridge.evidence.blobs import store_bytes
from opsbridge.evidence.storage import ArtifactStore
from opsbridge.mapping import PackSpec
from opsbridge.persistence.db import Database, DbContext
from opsbridge.persistence.models import (
    Artifact,
    Attempt,
    Case,
    ConversationMessage,
    Operation,
    OutboxEvent,
    Proposal,
)
from opsbridge.services import execution_admission as admission
from opsbridge.services.cases import transition
from opsbridge.telemetry import metrics, tracing

from . import jobs, source_check
from .investigation import StepFailed
from .jobs import LeaseLost as LeaseLost  # re-exported

EXECUTOR = "service:opsbridge-worker"
LOCAL_CONNECTOR = "opsbridge-local/1"
TERMINAL = frozenset({"confirmed", "failed", "outcome_unknown", "cancelled_before_dispatch"})
# Refusals after which the approval cannot be used as it is: the proposal is superseded and the
# case is back in review. A dry run's refusal (outbound_writes_disabled) leaves it standing.
SUPERSEDES = frozenset({"precondition_failed", source_check.CHANGED, source_check.UNVERIFIED})


@dataclass
class ExecutionDeps:
    db: Database
    # (tenant_id, connector name, operation context) → connector bound to that operation
    connector_for: Callable[[uuid.UUID, str, dict[str, Any]], TaskConnector]
    timeout_seconds: float
    lease_seconds: int
    # Where attempt requests/responses are kept (content-addressed, tenant-scoped); without
    # one only digests are recorded.
    store: ArtifactStore | None = None
    # The installation's OPSBRIDGE_OUTBOUND_WRITES: off, no write outside OpsBridge is admitted.
    outbound_writes_enabled: bool = True
    # The tenant's purchasing source (by organization) and pack, asked before every new external
    # write whether it still holds what was approved. Without them nothing can be verified, so
    # every external write is held (source_check.py).
    source_for: Callable[[str], PurchasingSource] | None = None
    pack_for: Callable[[str], PackSpec] | None = None


def _ctx(tenant_id: uuid.UUID) -> DbContext:
    return DbContext(tenant_id=tenant_id)


def _now() -> datetime:
    return datetime.now(UTC)


def marker_for(op: Operation) -> str:
    return admission.marker(op.operation_key)


def _guard(s: Session, job: jobs.ClaimedJob) -> None:
    if not jobs.holds_lease(s, job):
        raise LeaseLost(f"job {job.id} lease lost (token {job.fencing_token})")


def dispatch(deps: ExecutionDeps, job: jobs.ClaimedJob, *, source_checked: bool = False) -> None:
    op_id = uuid.UUID(job.payload["operation_id"])
    tid = job.tenant_id
    with deps.db.session(_ctx(tid)) as s:
        _guard(s, job)
        op = s.execute(
            select(Operation).where(Operation.id == op_id).with_for_update()
        ).scalar_one()
        if op.status in TERMINAL:
            return
        attempts = list(
            s.execute(
                select(Attempt).where(Attempt.operation_id == op.id).order_by(Attempt.started_at)
            ).scalars()
        )
        # The lease is measured on the database's clock, which recorded the start.
        now = s.execute(select(func.now())).scalar_one()
        in_flight = [
            a
            for a in attempts
            if a.status == "started"
            and a.started_at > now - timedelta(seconds=deps.lease_seconds)
            and a.fencing_token != job.fencing_token
        ]
        if in_flight:
            raise StepFailed("another attempt is in flight; backing off", retryable=True)
        needs_reconcile = any(a.status in ("started", "ambiguous_failure") for a in attempts)
        succeeded = [
            a for a in attempts if a.status == "succeeded" and a.kind == "dispatch" and a.remote_ref
        ]
        new_write = not succeeded and not needs_reconcile
        if new_write and _refused(deps, s, op):
            return  # nothing can have landed, so what follows would be a new write
        check_source = (
            new_write and not source_checked and op.action_type == "create_follow_up_task"
        )
        if not check_source:
            op.status = "executing"
            op.executed_by = EXECUTOR
            op.row_version += 1
        snapshot = _snapshot(op, attempts)
    if check_source:
        # The operation stays pending while the purchasing system is asked; then it is
        # admitted again under the lock, since the question took time.
        if not _source_refused(deps, job, snapshot):
            dispatch(deps, job, source_checked=True)
        return
    if snapshot["action_type"] != "create_follow_up_task":
        _execute_local(deps, job, snapshot)
        return
    try:
        connector = deps.connector_for(tid, snapshot["connector"], snapshot)
    except ConnectorUnavailable as exc:
        if succeeded or needs_reconcile:  # a write may have landed: a person must check
            _complete(
                deps, job, snapshot, "outcome_unknown",
                category="connector_unavailable", detail=str(exc), review=True,
            )  # fmt: skip
        else:  # nothing was sent
            _complete(
                deps, job, snapshot, "failed", category="connector_unavailable", detail=str(exc)
            )
        return
    try:
        if succeeded:  # created earlier; only read-back was missing
            remote_ref = succeeded[-1].remote_ref or ""
            _read_back(deps, job, snapshot, connector, remote_ref, parent=succeeded[-1].id)
            return
        if needs_reconcile:
            outcome = _reconcile(deps, job, snapshot, connector)
            if outcome in ("confirmed", "unknown"):
                return
            if outcome == "pending":  # no new write while an earlier one may still land
                raise StepFailed(_PENDING, retryable=True)
            # Proved absent: creating is a new write, so it needs the same checks.
            if _source_refused(deps, job, snapshot) or _refused_now(deps, job, snapshot):
                return
        _create(deps, job, snapshot, connector)
    finally:
        close = getattr(connector, "close", None)  # its HTTP client, whatever happened
        if callable(close):
            close()


def _refused(deps: ExecutionDeps, s: Session, op: Operation) -> bool:
    """Finish the operation instead of a new write if it was cancelled or is no longer
    eligible (services/execution_admission.py, shared with the casework tool); True when
    finished."""
    refused = admission.refusal(s, op, outbound_writes_enabled=deps.outbound_writes_enabled)
    if refused is None:
        return False
    if refused.category == "cancelled_by_user":
        finish_operation(
            s,
            op,
            "cancelled_before_dispatch",
            category="cancelled_by_user",
            cancellation="confirmed",
        )
    else:  # precondition_failed supersedes the proposal; outbound_writes_disabled does not
        finish_operation(
            s,
            op,
            "cancelled_before_dispatch",
            category=refused.category,
            detail=refused.detail,
            reasons=refused.problems,
        )
    return True


def _source_refused(deps: ExecutionDeps, job: jobs.ClaimedJob, snap: dict[str, Any]) -> bool:
    """Ask the purchasing system whether it still holds what was approved (source_check.py),
    outside any transaction. True when the operation was finished instead: nothing is sent."""
    tid = snap["tenant_id"]
    with deps.db.session(_ctx(tid)) as s:
        op = s.get(Operation, snap["operation_id"])
        assert op is not None
        expected = (
            source_check.expected_for(s, op.proposal_id, deps.pack_for)
            if deps.pack_for is not None
            else "no purchasing source is configured for checking before a write"
        )
    if isinstance(expected, str):
        result = source_check.SourceCheck("unverified", (expected,))
    elif deps.source_for is None:
        result = source_check.SourceCheck(
            "unverified", ("no purchasing source is configured for checking before a write",)
        )
    else:
        try:
            source = deps.source_for(expected.org)
        except (SourceUnavailable, SourceRecordInvalid) as exc:
            result = source_check.SourceCheck(
                "unverified", (f"the purchasing source could not be opened ({exc})",)
            )
        else:
            # Well inside the job's lease, which this check does not renew.
            result = source_check.verify(source, expected, budget_seconds=deps.lease_seconds / 2)
    with deps.db.session(_ctx(tid)) as s:
        _guard(s, job)
        op = s.execute(
            select(Operation).where(Operation.id == snap["operation_id"]).with_for_update()
        ).scalar_one()
        if op.status in TERMINAL:
            return True
        if result.status == "unchanged":
            audit.record(
                s,
                tenant_id=op.tenant_id,
                actor_kind="service",
                actor_id=EXECUTOR,
                on_behalf_of=op.approved_by,
                action="operation.source_verified",
                resource_type="operation",
                resource_id=str(op.id),
                outcome="ok",
                details=result.checked,
            )
            return False
        finish_operation(
            s,
            op,
            "cancelled_before_dispatch",
            category=result.category,
            detail=result.detail,
            reasons=result.problems,
        )
        return True


def _refused_now(deps: ExecutionDeps, job: jobs.ClaimedJob, snap: dict[str, Any]) -> bool:
    with deps.db.session(_ctx(snap["tenant_id"])) as s:
        _guard(s, job)
        op = s.execute(
            select(Operation).where(Operation.id == snap["operation_id"]).with_for_update()
        ).scalar_one()
        return _refused(deps, s, op)


def _snapshot(op: Operation, attempts: list[Attempt]) -> dict[str, Any]:
    return {
        "operation_id": op.id,
        "tenant_id": op.tenant_id,
        "case_id": op.case_id,
        "operation_key": op.operation_key,
        "action_type": op.action_type,
        "connector": op.connector,
        "payload": op.payload,
        "marker": marker_for(op),
        "retry_index": len(attempts),
        "last_attempt_id": attempts[-1].id if attempts else None,
        "approved_by": op.approved_by,
    }


_AUDIT_OUTCOME = {
    "confirmed": "ok",
    "outcome_unknown": "unknown",
    "cancelled_before_dispatch": "cancelled",
}


def finish_operation(
    s: Session,
    op: Operation,
    status: str,
    *,
    category: str | None = None,
    detail: str | None = None,
    reasons: Sequence[str] = (),
    remote_ref: str | None = None,
    confirmation: dict[str, Any] | None = None,
    cancellation: str | None = None,
    review: bool = False,
    actor: tuple[str, str] = ("service", EXECUTOR),
    count: bool = True,
) -> None:
    """Set an operation's outcome and everything that follows from it (case transition,
    proposal, outbox, audit, metrics), for the executor and for a person's review alike.
    `count` is False when the operation was already counted as finished (a review of an
    unknown outcome). `reasons` are why a write was not sent (cancelled before dispatch): they
    are kept on the operation, for the API and the Receiving tab, as well as audited."""
    if status in TERMINAL and count:
        finished = s.execute(select(func.now())).scalar_one()  # the clock op.created_at is on
        elapsed = (finished - op.created_at).total_seconds()
        connector = op.connector

        def _record() -> None:
            metrics.OPERATIONS_FINISHED.labels(status, connector).inc()
            metrics.EXECUTION_DURATION.labels(status).observe(max(elapsed, 0.0))

        metrics.after_commit(s, _record)
        tracing.set_ids(operation_id=op.id, remote_ref=remote_ref or op.remote_ref)
        trace.get_current_span().set_attribute("opsbridge.operation.status", status)
    op.status = status
    op.failure_category = category if status != "confirmed" else None
    if status == "cancelled_before_dispatch" and reasons:
        op.refusal_reasons = list(reasons)
    op.remote_ref = remote_ref or op.remote_ref
    op.confirmation = confirmation or op.confirmation
    op.review_required = review
    if cancellation:
        op.cancellation = cancellation
    elif op.cancellation == "requested" and status == "confirmed":
        op.failure_category = "cancellation_too_late"
    op.row_version += 1
    case = s.execute(select(Case).where(Case.id == op.case_id).with_for_update()).scalar_one()
    if (
        status == "confirmed"
        and op.action_type != "record_review_note"
        and case.status == "awaiting_review"
    ):
        transition(case, "follow_up_pending")  # follow-up done; the business exception stays open
    if status == "cancelled_before_dispatch" and category in SUPERSEDES:
        pr = s.get(Proposal, op.proposal_id)
        if pr is not None and pr.status == "approved":
            pr.status = "superseded"
            pr.status_changed_at = func.now()
    if status == "confirmed":
        s.execute(
            text(
                "UPDATE outbox_events SET delivered_at = now() WHERE aggregate_id = :id "
                "AND delivered_at IS NULL"
            ),
            {"id": op.id},
        )
    audit.record(
        s,
        tenant_id=op.tenant_id,
        actor_kind=actor[0],
        actor_id=actor[1],
        on_behalf_of=op.approved_by if actor[0] == "service" else None,
        action=f"operation.{status}",
        resource_type="operation",
        resource_id=str(op.id),
        outcome=_AUDIT_OUTCOME.get(status, status),
        details={"category": category, "detail": (detail or "")[:500], "remote_ref": remote_ref},
    )


def _keep(
    deps: ExecutionDeps, s: Session, tid: uuid.UUID, kind: str, payload: Any
) -> uuid.UUID | None:
    """Store a canonical-JSON copy of an attempt's request or response; its digest equals the
    digest recorded on the attempt. Retention (`tool_artifacts_days`) applies to it."""
    if deps.store is None:
        return None
    data = canonical_json(payload).encode("utf-8")
    key, sha = store_bytes(s, deps.store, tid, data)
    art = Artifact(
        tenant_id=tid,
        kind=kind,
        sha256=sha,
        size_bytes=len(data),
        content_type="application/json",
        storage_key=key,
        classification="internal",
    )
    s.add(art)
    s.flush()
    return art.id


def _new_attempt(
    deps: ExecutionDeps,
    job: jobs.ClaimedJob,
    snap: dict[str, Any],
    kind: str,
    tool: str,
    args: dict[str, Any],
    connector_version: str,
    deadline_at: datetime | None = None,
) -> uuid.UUID:
    with deps.db.session(_ctx(snap["tenant_id"])) as s:
        _guard(s, job)
        retry_index = s.execute(
            select(Attempt).where(Attempt.operation_id == snap["operation_id"])
        ).all()
        parent = s.execute(
            select(Attempt.id)
            .where(Attempt.operation_id == snap["operation_id"])
            .order_by(Attempt.started_at.desc())
            .limit(1)
        ).scalar()
        a = Attempt(
            tenant_id=snap["tenant_id"],
            case_id=snap["case_id"],
            run_id=None,
            step_id="dispatch_operation",
            operation_id=snap["operation_id"],
            parent_attempt_id=parent,
            retry_index=len(retry_index),
            kind=kind,
            tool_name=tool,
            connector_version=connector_version,
            operation_key=snap["operation_key"],
            status="started",
            input_digest=digest(args),
            input_artifact_id=_keep(deps, s, snap["tenant_id"], "tool_request", args),
            response_mode="live",
            worker_id=job.lease_owner,
            fencing_token=job.fencing_token,
            deadline_at=deadline_at,
        )
        s.add(a)
        s.flush()
        attempt_id = a.id
    # Child of the job span; ends in _close_attempt with the outcome.
    sp = tracing.tracer.start_span(f"connector {tool}")
    tracing.set_ids(
        sp,
        tenant_id=snap["tenant_id"],
        case_id=snap["case_id"],
        operation_id=snap["operation_id"],
        attempt_id=attempt_id,
    )
    sp.set_attribute("opsbridge.connector.phase", kind)
    sp.set_attribute("opsbridge.connector.version", connector_version)
    _OPEN[attempt_id] = (sp, time.monotonic(), kind)
    return attempt_id


# attempt id -> (span, start, phase) for attempts opened by this worker process
_OPEN: dict[uuid.UUID, tuple[Span, float, str]] = {}


def _close_attempt(
    deps: ExecutionDeps,
    tid: uuid.UUID,
    attempt_id: uuid.UUID,
    status: str,
    *,
    output: Any = None,
    category: str | None = None,
    detail: str | None = None,
    remote_ref: str | None = None,
) -> None:
    # Attempt outcomes are facts and are always recorded, even by a worker whose lease expired.
    with deps.db.session(_ctx(tid)) as s:
        a = s.get(Attempt, attempt_id)
        assert a is not None
        a.status = status
        a.output_digest = digest(output) if output is not None else None
        if output is not None:
            a.output_artifact_id = _keep(deps, s, tid, "tool_response", output)
        a.error_category = category
        a.error_detail = (detail or "")[:1000] or None
        a.remote_ref = remote_ref
        a.finished_at = _now()
    opened = _OPEN.pop(attempt_id, None)
    if opened is not None:
        sp, started, phase = opened
        sp.set_attribute("opsbridge.attempt.status", status)
        if category:
            sp.set_attribute("opsbridge.attempt.category", category)
        tracing.set_ids(sp, remote_ref=remote_ref)
        if status != "succeeded":
            sp.set_status(Status(StatusCode.ERROR, category or status))
        sp.end()
        metrics.CONNECTOR_ATTEMPTS.labels(phase, status).inc()
        metrics.CONNECTOR_DURATION.labels(phase).observe(time.monotonic() - started)


def _complete(
    deps: ExecutionDeps, job: jobs.ClaimedJob, snap: dict[str, Any], status: str, **kw: Any
) -> None:
    with deps.db.session(_ctx(snap["tenant_id"])) as s:
        _guard(s, job)
        op = s.execute(
            select(Operation).where(Operation.id == snap["operation_id"]).with_for_update()
        ).scalar_one()
        finish_operation(s, op, status, **kw)


def _task_request(snap: dict[str, Any], deadline: float | None = None) -> TaskRequest:
    # Exactly the approved outbound text (re-checked before this write).
    return admission.approved_request(snap["payload"], snap["operation_key"], deadline=deadline)


def _remote_dict(t: RemoteTask) -> dict[str, Any]:
    return {"remote_ref": t.remote_ref, "url": t.url, "marker": t.marker, "title": t.title}


def _create(
    deps: ExecutionDeps, job: jobs.ClaimedJob, snap: dict[str, Any], connector: TaskConnector
) -> None:
    # The provider must not commit the task after this moment (when it honours deadlines):
    # that is what lets a later lookup that finds nothing prove it did not happen.
    deadline = datetime.now(UTC) + timedelta(seconds=deps.timeout_seconds)
    req = _task_request(snap, deadline.timestamp())
    key = snap["operation_key"] if connector.capabilities.idempotency_keys else None
    args = {  # the complete request as sent, so the attempt's digest covers the body too
        "destination": snap["payload"]["destination"],
        "title": req.title,
        "body": req.body,
        "assignee_group": req.assignee_group,
        "marker": req.marker,
        "idempotency_key": key,
        "deadline": deadline.isoformat(),
    }
    attempt_id = _new_attempt(
        deps, job, snap, "dispatch", "create_follow_up_task", args, connector.version, deadline
    )
    # A boundary behind another hop admits this attempt once (casework MCP).
    req = replace(req, attempt_id=str(attempt_id))
    try:
        task = connector.create(req, key, deps.timeout_seconds)
    except NotAdmitted as exc:
        # The write boundary refused it when the request reached it: nothing was sent. The
        # executor's own admission, run again, finishes the operation with the same reasons.
        _close_attempt(
            deps,
            snap["tenant_id"],
            attempt_id,
            "definite_failure",
            category="not_admitted",
            detail=str(exc),
        )
        if not _refused_now(deps, job, snap):
            _complete(deps, job, snap, "failed", category="not_admitted", detail=str(exc))
        return
    except DefiniteFailure as exc:
        _close_attempt(
            deps,
            snap["tenant_id"],
            attempt_id,
            "definite_failure",
            category="definite",
            detail=str(exc),
        )
        if exc.retryable:
            raise StepFailed(f"definite retryable failure: {exc}", retryable=True) from exc
        _complete(deps, job, snap, "failed", category="rejected_by_provider", detail=str(exc))
        return
    except AmbiguousFailure as exc:
        _close_attempt(
            deps,
            snap["tenant_id"],
            attempt_id,
            "ambiguous_failure",
            category="ambiguous",
            detail=str(exc),
        )
        outcome = _reconcile(deps, job, snap, connector)
        if outcome == "absent":
            # The earlier write did not happen (proved) or a resend cannot duplicate it.
            raise StepFailed(
                "ambiguous failure reconciled as absent; will retry", retryable=True
            ) from exc
        if outcome == "pending":
            raise StepFailed(_PENDING, retryable=True) from exc
        return
    _close_attempt(
        deps,
        snap["tenant_id"],
        attempt_id,
        "succeeded",
        output=_remote_dict(task),
        remote_ref=task.remote_ref,
    )
    _read_back(deps, job, snap, connector, task.remote_ref, parent=attempt_id)


def _read_back(
    deps: ExecutionDeps,
    job: jobs.ClaimedJob,
    snap: dict[str, Any],
    connector: TaskConnector,
    remote_ref: str,
    parent: uuid.UUID,
) -> None:
    attempt_id = _new_attempt(
        deps,
        job,
        snap,
        "readback",
        "get_follow_up_task",
        {"remote_ref": remote_ref},
        connector.version,
    )
    try:
        task = connector.get(remote_ref, deps.timeout_seconds)
    except LookupUnavailable as exc:
        _close_attempt(
            deps,
            snap["tenant_id"],
            attempt_id,
            "ambiguous_failure",
            category="readback_unavailable",
            detail=str(exc),
        )
        raise StepFailed(
            "created but read-back unavailable; will retry read-back", retryable=True
        ) from exc
    if task is None or task.marker != snap["marker"]:
        _close_attempt(
            deps,
            snap["tenant_id"],
            attempt_id,
            "definite_failure",
            category="readback_mismatch",
            detail="task missing or marker mismatch",
        )
        _complete(
            deps,
            job,
            snap,
            "outcome_unknown",
            category="readback_mismatch",
            remote_ref=remote_ref,
            review=True,
        )
        return
    _close_attempt(
        deps,
        snap["tenant_id"],
        attempt_id,
        "succeeded",
        output=_remote_dict(task),
        remote_ref=remote_ref,
    )
    _complete(
        deps,
        job,
        snap,
        "confirmed",
        remote_ref=remote_ref,
        confirmation={
            "method": "read_back",
            "marker": snap["marker"],
            "task": _remote_dict(task),
            "at": _now().isoformat(),
        },
    )


def _reconcile(
    deps: ExecutionDeps, job: jobs.ClaimedJob, snap: dict[str, Any], connector: TaskConnector
) -> str:
    """Returns 'confirmed', 'absent' (safe to create), 'pending' (look again later: an earlier
    create may still land) or 'unknown' (review required).

    Finding nothing proves absence only when no earlier create can still be committed: the
    provider honours request deadlines and every earlier create's deadline (plus a clock
    allowance) has passed. With idempotency keys a resend cannot duplicate, so it is safe."""
    caps = connector.capabilities
    if caps.lookup != "none":
        attempt_id = _new_attempt(
            deps,
            job,
            snap,
            "reconcile",
            "reconcile_operation",
            {"marker": snap["marker"]},
            connector.version,
        )
        try:
            found = connector.find_by_marker(snap["marker"], deps.timeout_seconds)
        except LookupUnavailable as exc:
            _close_attempt(
                deps,
                snap["tenant_id"],
                attempt_id,
                "ambiguous_failure",
                category="lookup_unavailable",
                detail=str(exc),
            )
            found = None
        if found is not None:
            _close_attempt(
                deps,
                snap["tenant_id"],
                attempt_id,
                "succeeded",
                output=[_remote_dict(t) for t in found],
            )
            if len(found) == 1:
                _complete(
                    deps,
                    job,
                    snap,
                    "confirmed",
                    remote_ref=found[0].remote_ref,
                    confirmation={
                        "method": "reconciled_by_marker",
                        "marker": snap["marker"],
                        "task": _remote_dict(found[0]),
                        "at": _now().isoformat(),
                    },
                )
                return "confirmed"
            if len(found) > 1:
                _complete(
                    deps,
                    job,
                    snap,
                    "outcome_unknown",
                    category="duplicates_found",
                    detail=f"{len(found)} tasks carry this marker",
                    review=True,
                )
                return "unknown"
            if caps.lookup == "strong" and not caps.idempotency_keys and caps.request_deadlines:
                settled = _creates_settled_at(deps, snap)
                if settled is not None:
                    return "absent" if _now() >= settled else "pending"
    if caps.idempotency_keys:
        return "absent"  # re-sending with the same idempotency key cannot create a duplicate
    _complete(
        deps,
        job,
        snap,
        "outcome_unknown",
        category="unreconcilable",
        detail="no idempotency key support and no conclusive lookup; human review required",
        review=True,
    )
    return "unknown"


_PENDING = "an earlier create may still land until its deadline passes; checking again later"
# Allowance for clock difference between the worker, which sets a deadline, and the provider,
# which enforces it.
DEADLINE_ALLOWANCE = timedelta(seconds=2)


def _creates_settled_at(deps: ExecutionDeps, snap: dict[str, Any]) -> datetime | None:
    """When no earlier create of this operation can still be committed: the latest create
    deadline plus the clock allowance. None when a create went out without a deadline
    (before 0018), so absence cannot be proved for it."""
    with deps.db.session(_ctx(snap["tenant_id"])) as s:
        deadlines = (
            s.execute(
                select(Attempt.deadline_at).where(
                    Attempt.operation_id == snap["operation_id"], Attempt.kind == "dispatch"
                )
            )
            .scalars()
            .all()
        )
    if not deadlines or any(d is None for d in deadlines):
        return None
    return max(d for d in deadlines if d is not None) + DEADLINE_ALLOWANCE


def _execute_local(deps: ExecutionDeps, job: jobs.ClaimedJob, snap: dict[str, Any]) -> None:
    """OpsBridge-internal actions: same ledger, no external side effect. The effect, its
    attempt, the outbox event and the operation's confirmation commit in ONE transaction:
    nothing remote can be uncertain, so a worker that dies part-way leaves nothing behind
    and the retry applies the action once (one succeeded local attempt per operation is
    also enforced by a unique index, migration 0010)."""
    params = snap["payload"]["parameters"]
    tid = snap["tenant_id"]
    with deps.db.session(_ctx(tid)) as s:
        _guard(s, job)
        op = s.execute(
            select(Operation).where(Operation.id == snap["operation_id"]).with_for_update()
        ).scalar_one()
        if op.status in TERMINAL or _refused(deps, s, op):
            return
        case = s.execute(
            select(Case).where(Case.id == snap["case_id"]).with_for_update()
        ).scalar_one()
        if snap["action_type"] == "assign_case":
            case.assignee_group = params["assignee_group"]
            ref = f"case:{case.id}:assignee_group"
        else:
            seq = (
                s.execute(
                    text(
                        "SELECT coalesce(max(seq), 0) FROM conversation_messages WHERE case_id = :c"
                    ),
                    {"c": case.id},
                ).scalar_one()
            ) + 1
            kind = (
                "Supplier message DRAFT (not sent)"
                if snap["action_type"] == "create_supplier_message_draft"
                else "Review note"
            )
            body = f"{kind}: {params['title']}\n\n{params.get('body', '')}"
            msg = ConversationMessage(
                tenant_id=tid,
                case_id=case.id,
                seq=seq,
                author_kind="system",
                author_id=None,
                body=body,
                body_sha256=digest({"body": body}),
            )
            s.add(msg)
            s.flush()
            ref = f"message:{msg.id}"
        earlier = list(
            s.execute(
                select(Attempt.id).where(Attempt.operation_id == op.id).order_by(Attempt.started_at)
            ).scalars()
        )
        output = {"ref": ref}
        s.add(
            Attempt(
                tenant_id=tid,
                case_id=case.id,
                run_id=None,
                step_id="dispatch_operation",
                operation_id=op.id,
                parent_attempt_id=earlier[-1] if earlier else None,
                retry_index=len(earlier),
                kind="dispatch",
                tool_name=snap["action_type"],
                connector_version=LOCAL_CONNECTOR,
                operation_key=snap["operation_key"],
                status="succeeded",
                input_digest=digest(params),
                input_artifact_id=_keep(deps, s, tid, "tool_request", params),
                output_digest=digest(output),
                output_artifact_id=_keep(deps, s, tid, "tool_response", output),
                response_mode="live",
                remote_ref=ref,
                worker_id=job.lease_owner,
                fencing_token=job.fencing_token,
                finished_at=_now(),
            )
        )
        s.add(
            OutboxEvent(
                tenant_id=tid,
                event_type="operation.local_applied",
                aggregate_type="operation",
                aggregate_id=op.id,
                payload=output,
            )
        )
        finish_operation(
            s,
            op,
            "confirmed",
            remote_ref=ref,
            confirmation={"method": "local_transaction", "ref": ref, "at": _now().isoformat()},
        )
        metrics.after_commit(
            s, lambda: metrics.CONNECTOR_ATTEMPTS.labels("dispatch", "succeeded").inc()
        )


def mark_unknown_after_exhaustion(db: Database, job: jobs.ClaimedJob, error: str) -> None:
    """Called when a dispatch job is dead: never leave an operation silently 'executing'."""
    op_id = uuid.UUID(job.payload["operation_id"])
    with db.session(_ctx(job.tenant_id)) as s:
        op = s.execute(
            select(Operation).where(Operation.id == op_id).with_for_update()
        ).scalar_one()
        if op.status in TERMINAL:
            return
        attempted = (
            s.execute(select(Attempt.id).where(Attempt.operation_id == op.id).limit(1)).first()
            is not None
        )
        if op.status == "pending_dispatch" and not attempted:
            finish_operation(s, op, "failed", category="dispatch_exhausted", detail=error)
        else:
            finish_operation(
                s, op, "outcome_unknown", category="dispatch_exhausted", detail=error, review=True
            )
