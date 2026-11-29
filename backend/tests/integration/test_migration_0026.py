"""Migration 0026 on real PostgreSQL: why an operation was not sent, kept on the operation.

Rehearsed on a database holding a refused operation: the downgrade drops only the column and
keeps the operation; the upgrade adds it back empty, as on an install upgraded with refused
operations already recorded. The API then lists no reasons for that operation, and the
Receiving tab takes them from the audit log, as it did before 0026.
"""

from __future__ import annotations

from argparse import Namespace
from collections.abc import Iterator
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

from opsbridge.config import REPO_ROOT
from opsbridge.persistence.db import Database, DbContext

from .conftest import TEST_DB
from .test_approvals_execution import operations
from .test_receiving_disposition import approved_held, released, tenant_id, view

pytestmark = pytest.mark.integration
EXPIRED = "approval expired before dispatch"


@pytest.fixture
def alembic_cfg() -> Iterator[Config]:
    cfg = Config(str(REPO_ROOT / "backend" / "alembic.ini"))
    cfg.cmd_opts = Namespace(x=[f"db={TEST_DB}"])  # type: ignore[assignment]
    yield cfg
    command.upgrade(cfg, "head")  # leave the test database as the other tests expect it


def _column(engine: Engine) -> bool:
    with engine.begin() as conn:
        return bool(
            conn.execute(
                text(
                    "SELECT 1 FROM information_schema.columns WHERE table_name = "
                    "'operations' AND column_name = 'refusal_reasons'"
                )
            ).first()
        )


def _operations(engine: Engine) -> list[Any]:
    with engine.begin() as conn:
        return list(
            conn.execute(text("SELECT id, status, failure_category FROM operations ORDER BY id"))
        )


def test_0026_keeps_every_operation_and_older_refusals_read_their_reasons_from_the_audit(
    stack: dict[str, Any], alembic_cfg: Config, migrator_engine: Engine, worker_db: Database
) -> None:
    st = stack
    _case, case_id = approved_held(st, worker_db, "4715")
    with Database(migrator_engine).session(DbContext(tenant_id=tenant_id(migrator_engine))) as s:
        s.execute(
            text(
                "UPDATE approval_decisions SET expires_at = now() - interval '1 second' "
                "WHERE proposal_id IN (SELECT id FROM proposals WHERE case_id = :c)"
            ),
            {"c": case_id},
        )
    released(st, worker_db)
    [op] = operations(st, case_id)
    assert op["refusal_reasons"] == [EXPIRED]
    held = _operations(migrator_engine)

    command.downgrade(alembic_cfg, "0025")
    assert not _column(migrator_engine) and _operations(migrator_engine) == held
    command.upgrade(alembic_cfg, "0026")
    assert _column(migrator_engine) and _operations(migrator_engine) == held

    # Refused before the upgrade: no reasons on the operation, the same words in the view.
    [op] = operations(st, case_id)
    assert (op["failure_category"], op["refusal_reasons"]) == ("precondition_failed", [])
    [since] = view(st, case_id)["since_approval"]
    assert since["requires"] == (
        f"review: nothing was sent: the approval no longer holds ({EXPIRED})"
    )
