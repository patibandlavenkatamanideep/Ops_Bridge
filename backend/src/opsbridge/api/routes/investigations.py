"""Investigation runs, investigation versions, evidence, corrections and resolution."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from opsbridge.evidence.storage import artifact_store
from opsbridge.services import investigations as svc

from ..deps import CurrentPrincipal, State
from ..errors import ApiError, conflict, not_found
from .cases import CaseOut, case_out

log = logging.getLogger("opsbridge.api.evidence")

router = APIRouter(prefix="/api/v1/tenants/{tenant}/cases/{case_id}", tags=["investigations"])


class RunOut(BaseModel):
    run_id: str
    status: str
    model_mode: str
    workflow_version: str
    created_at: str
    started_at: str | None
    finished_at: str | None
    error: str | None
    steps: list[dict[str, Any]] = Field(default_factory=list)


class InvestigationOut(BaseModel):
    schema_version: Literal[1] = 1
    id: str
    version: int
    outcome: str
    evidence_readiness: str
    findings: list[dict[str, Any]]
    explanation: str
    explanation_origin: str
    recommendation: dict[str, Any]
    uncertainty: list[str]
    citations: list[dict[str, Any]]
    evidence_visible: bool
    policy_ref: str
    rules_version: str
    source_manifest: list[dict[str, Any]]
    source_manifest_digest: str
    created_at: str
    history: list[dict[str, Any]]
    # Mode requested, data routing from policy, and why a model was or was not used.
    model_routing: dict[str, Any] | None = None
    # Why this result may no longer be acted on (changed evidence or policy, purchasing data
    # past its age limit, a newer version); None while it is current.
    stale_reason: str | None = None
    source_read_at: str | None = None  # when it read the purchasing system


class EvidenceRefOut(BaseModel):
    document_id: str
    version_id: str
    sha256: str
    locator: str
    field: str


class RejectionOut(BaseModel):
    source: str  # the receipt number, or the rejection event's id
    receipt_number: str | None
    quantity: str | None
    reason: str | None
    occurred: str | None  # as the source states it
    occurred_precision: Literal["date", "time", "unknown"]
    late: bool  # recorded as its own event after the receipt
    evidence: list[EvidenceRefOut]


class PositionProblemOut(BaseModel):
    status: str
    code: str
    detail: str


class ReceivingLineOut(BaseModel):
    """One PO line, in its unit. A null quantity is unknown, never zero."""

    po_line_number: str
    unit: str
    ordered: str | None
    delivered: str | None
    accepted: str | None
    rejected: str | None
    undelivered: str | None
    returned_after_acceptance: str | None
    returned: str | None
    replacement_promised: str | None
    replacement_delivered: str | None
    replacement_accepted: str | None
    credit_promised: str | None
    credit_posted: str | None
    credits_elsewhere: list[str]
    covered: str | None
    open_rejected: str | None
    disposition: str
    invoiced: str | None
    matched: str | None
    disputed: str | None
    rejections: list[RejectionOut]
    problems: list[PositionProblemOut]
    evidence: list[EvidenceRefOut]


class SplitOut(BaseModel):
    hold: str | None  # whole_invoice | disputed_portion | unconfigured
    matched_quantity: str | None
    disputed_quantity: str | None
    unit: str | None
    summary: str


class BasisOut(BaseModel):
    finding_id: str
    reason_code: str
    summary: str


class QuestionOut(BaseModel):
    decision: str | None
    action_type: str | None
    owner: str | None
    owner_configured: bool
    title: str | None
    basis: list[BasisOut]


class TimelineEntryOut(BaseModel):
    kind: Literal["receipt", "event", "approval", "execution"]
    id: str
    event_type: str | None = None
    summary: str
    occurred: str | None
    occurred_precision: Literal["date", "time", "unknown"]
    recorded_at: str
    current: bool
    superseded_at: str | None = None
    after_approval: bool
    document_id: str | None = None
    document_title: str | None = None
    version_id: str | None = None
    version_no: int | None = None
    withdrawn: bool | None = None


class FieldChangeOut(BaseModel):
    record_type: str
    record_key: str  # where the record sits in this version (a JSON index, CSV row, PDF line)
    # The record as the document names it ("goods receipt GR-1, PO line 2"); a revision's
    # records are paired by this, not by position.
    record: str
    field_path: str
    before: str | None
    after: str | None


class ChangeOut(BaseModel):
    change: str  # added | no longer current | revised | corrected
    document_title: str
    kind: str
    version_no: int
    recorded_at: str
    previous_version_no: int | None = None  # revised: the version the approval rested on
    # revised: the values that differ, as the source delivered each version; corrected: the
    # corrected field.
    fields: list[FieldChangeOut] = Field(default_factory=list)
    fields_not_shown: int = 0
    reason: str | None = None  # corrected: the correction's reason


class SinceApprovalOut(BaseModel):
    proposal_id: str
    action_type: str
    proposal_status: str
    approved_at: str
    operation_status: str | None
    changes: list[ChangeOut]
    requires: str


class UnattachedEventOut(BaseModel):
    event_id: str
    po_line_number: str


class ReceivingOut(BaseModel):
    """docs/receiving-disposition.md: positions from the current records, the split the
    latest investigation concluded, and what changed since each approval."""

    invoice_number: str
    po_number: str | None
    investigation_version: int
    rules_version: str
    policy_ref: str
    lines: list[ReceivingLineOut]
    unattached_events: list[UnattachedEventOut]
    split: SplitOut | None
    question: QuestionOut
    timeline: list[TimelineEntryOut]
    since_approval: list[SinceApprovalOut]


class DocumentVersionOut(BaseModel):
    version_id: str
    version_no: int
    raw_sha256: str
    normalized_sha256: str | None
    normalization_version: str | None
    content_type: str
    page_count: int | None
    parse_status: str
    parse_detail: str | None
    created_at: str


class DocumentOut(BaseModel):
    document_id: str
    title: str
    kind: str
    role: str
    origin: str
    classification: str
    withdrawn_at: str | None = None  # the source system no longer holds it
    versions: list[DocumentVersionOut]


class DocumentList(BaseModel):
    items: list[DocumentOut]


class CorrectionOut(BaseModel):
    correction_id: str
    previous_value: str | None
    new_value: str | None
    reason: str
    author: str
    created_at: str


class FieldOut(BaseModel):
    field_id: str
    record_type: str
    record_key: str
    field_path: str
    original_value: str | None
    current_value: str | None
    value_type: str
    locator: str
    method: str
    status: str
    correctable: bool  # matching applies a correction to this field
    note: str | None
    corrections: list[CorrectionOut]


class ChunkOut(BaseModel):
    locator: str
    page: int | None
    line_start: int | None
    line_end: int | None
    text: str


class VersionDetailOut(BaseModel):
    document: dict[str, str]
    version: dict[str, Any]
    fields: list[FieldOut]
    chunks: list[ChunkOut]


class CorrectionCreated(BaseModel):
    correction_id: str
    field_id: str
    previous_value: str | None
    new_value: str


class StartIn(BaseModel):
    model_mode: Literal["rules_only", "mock", "anthropic", "ollama"] | None = None


class CorrectionIn(BaseModel):
    new_value: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=5, max_length=1000)
    expected_current_value: str | None = Field(default=None, max_length=500)


class ResolveIn(BaseModel):
    note: str = Field(default="", max_length=2000)


def _run_out(run: Any, steps: list[Any] | None = None) -> RunOut:
    return RunOut(
        run_id=str(run.id),
        status=run.status,
        model_mode=run.model_mode,
        workflow_version=run.workflow_version,
        created_at=run.created_at.isoformat(),
        started_at=run.started_at.isoformat() if run.started_at else None,
        finished_at=run.finished_at.isoformat() if run.finished_at else None,
        error=run.error,
        steps=[
            {
                "name": s.step_name,
                "status": s.status,
                "started_at": s.started_at.isoformat() if s.started_at else None,
                "finished_at": s.finished_at.isoformat() if s.finished_at else None,
                "error": s.error,
            }
            for s in (steps or [])
        ],
    )


def _map_errors(exc: Exception) -> ApiError:
    if isinstance(exc, svc.NotFound):
        return not_found(str(exc) or "resource")
    if isinstance(exc, svc.Conflict):
        return conflict(exc.code, str(exc), exc.details)
    raise exc


@router.post("/investigations", response_model=RunOut, status_code=202)
def start(
    case_id: uuid.UUID,
    principal: CurrentPrincipal,
    state: State,
    request: Request,
    response: Response,
    body: StartIn | None = None,
) -> RunOut:
    try:
        run, created = svc.start_investigation(
            state.db,
            principal,
            case_id,
            body.model_mode if body else None,
            request.state.correlation_id,
            enforce_quota=state.settings.quotas_enabled,
        )
    except (svc.NotFound, svc.Conflict) as exc:
        raise _map_errors(exc) from exc
    except svc.QuotaExceeded as exc:
        raise ApiError(
            429,
            "quota_exceeded",
            str(exc),
            retryable=True,
            details={"retry_after_seconds": exc.retry_after_seconds},
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    if not created:
        response.status_code = 200
    return _run_out(run)


@router.get("/runs/{run_id}", response_model=RunOut)
def run_status(
    case_id: uuid.UUID, run_id: uuid.UUID, principal: CurrentPrincipal, state: State
) -> RunOut:
    try:
        run, steps = svc.get_run(state.db, principal, case_id, run_id)
    except svc.NotFound as exc:
        raise _map_errors(exc) from exc
    return _run_out(run, steps)


@router.get("/investigation", response_model=InvestigationOut)
def latest(
    case_id: uuid.UUID, principal: CurrentPrincipal, state: State, version: int | None = None
) -> InvestigationOut:
    try:
        view = svc.latest_investigation(state.db, principal, case_id, version)
    except svc.NotFound as exc:
        raise _map_errors(exc) from exc
    if view is None:
        raise not_found("investigation")
    iv = view.version
    findings = iv.findings
    if not view.evidence_visible:  # requesters see outcomes, not evidence locations/values
        findings = [
            {k: v for k, v in f.items() if k not in ("evidence", "values")} for f in findings
        ]
    return InvestigationOut(
        id=str(iv.id),
        version=iv.version,
        outcome=iv.outcome,
        evidence_readiness=iv.evidence_readiness,
        findings=findings,
        explanation=iv.explanation,
        explanation_origin=iv.explanation_origin,
        recommendation=iv.recommendation,
        uncertainty=iv.uncertainty,
        citations=view.citations,
        evidence_visible=view.evidence_visible,
        policy_ref=iv.policy_ref,
        rules_version=iv.rules_version,
        source_manifest=iv.source_manifest if view.evidence_visible else [],
        source_manifest_digest=iv.source_manifest_digest,
        created_at=iv.created_at.isoformat(),
        history=view.versions,
        model_routing=view.model_routing,
        stale_reason=view.stale_reason,
        source_read_at=view.source_read_at,
    )


@router.get("/receiving", response_model=ReceivingOut)
def receiving(case_id: uuid.UUID, principal: CurrentPrincipal, state: State) -> dict[str, Any]:
    from opsbridge.services.receiving import receiving_view

    try:
        return receiving_view(state.db, principal, case_id)
    except svc.NotFound as exc:
        raise _map_errors(exc) from exc


@router.get("/documents", response_model=DocumentList)
def documents(case_id: uuid.UUID, principal: CurrentPrincipal, state: State) -> dict[str, Any]:
    try:
        return {"items": svc.case_documents(state.db, principal, case_id)}
    except svc.NotFound as exc:
        raise _map_errors(exc) from exc


@router.get("/documents/versions/{version_id}", response_model=VersionDetailOut)
def version(
    case_id: uuid.UUID, version_id: uuid.UUID, principal: CurrentPrincipal, state: State
) -> dict[str, Any]:
    try:
        return svc.version_detail(state.db, principal, case_id, version_id)
    except svc.NotFound as exc:
        raise _map_errors(exc) from exc


@router.get("/documents/versions/{version_id}/original")
def original(
    case_id: uuid.UUID, version_id: uuid.UUID, principal: CurrentPrincipal, state: State
) -> Response:
    try:
        data, ctype, name = svc.raw_document(
            state.db,
            artifact_store(state.settings),
            principal,
            case_id,
            version_id,
        )
    except svc.NotFound as exc:
        raise _map_errors(exc) from exc
    except svc.EvidenceIntegrityError as exc:
        log.error("stored original %s does not match its digest; not served", exc)
        raise ApiError(
            500,
            "evidence_integrity_failed",
            "The stored original no longer matches its recorded digest and is not served. "
            "Restore it from a backup.",
        ) from exc
    return Response(
        content=data,
        media_type=ctype,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "no-store",
        },
    )


@router.post("/fields/{field_id}/corrections", status_code=201, response_model=CorrectionCreated)
def correct(
    case_id: uuid.UUID,
    field_id: uuid.UUID,
    body: CorrectionIn,
    principal: CurrentPrincipal,
    state: State,
    request: Request,
) -> dict[str, Any]:
    try:
        return svc.correct_field(
            state.db,
            principal,
            case_id,
            field_id,
            body.new_value,
            body.reason,
            body.expected_current_value,
            request.state.correlation_id,
        )
    except (svc.NotFound, svc.Conflict) as exc:
        raise _map_errors(exc) from exc


@router.post("/resolve", response_model=CaseOut)
def resolve(
    case_id: uuid.UUID, body: ResolveIn, principal: CurrentPrincipal, state: State, request: Request
) -> CaseOut:
    try:
        case = svc.resolve_case(
            state.db, principal, case_id, body.note, request.state.correlation_id
        )
    except (svc.NotFound, svc.Conflict) as exc:
        raise _map_errors(exc) from exc
    return case_out(case)
