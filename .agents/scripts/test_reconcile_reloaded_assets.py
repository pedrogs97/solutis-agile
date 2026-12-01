"""Testes unitários (TDD) para o script reconcile_reloaded_assets.py."""

from __future__ import annotations

import importlib.util
import sys
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
MANAGER_BACK = REPO_ROOT / "solutis_manager_back"
if str(MANAGER_BACK) not in sys.path:
    sys.path.insert(0, str(MANAGER_BACK))

SCRIPT_PATH = Path(__file__).resolve().parent / "reconcile_reloaded_assets.py"
spec = importlib.util.spec_from_file_location("reconcile_reloaded_assets", SCRIPT_PATH)
reconcile = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
spec.loader.exec_module(reconcile)

reconcile._import_models()
from src.asset.models import (  # noqa: E402
    AssetModel,
    AssetStatusHistoricModel,
    AssetStatusModel,
)
from src.database import Base  # noqa: E402
from src.datasync.models import AssetTOTVSModel  # noqa: E402


@pytest.fixture()
def db_session():
    """Cria banco SQLite em memória com FK constraints habilitadas."""
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    try:
        # Status básico
        session.add(AssetStatusModel(id=1, name="Disponível"))
        session.add(AssetStatusModel(id=2, name="Comodato"))
        session.commit()
        yield session
    finally:
        session.close()


def test_normalize_tombo():
    assert reconcile.normalize_tombo("004117") == "4117"
    assert reconcile.normalize_tombo(" 4117 ") == "4117"
    assert reconcile.normalize_tombo("0000") == ""
    assert reconcile.normalize_tombo("S/N") == ""
    assert reconcile.normalize_tombo(None) == ""
    assert reconcile.normalize_tombo("PAT-123") == "PAT-123"


def test_all_duplicates_and_safe_execute_without_unique_or_fk_error(db_session):
    """Verifica detecção global, ordem segura de DELETE->flush->UPDATE e limpeza de FK/assets_totvs."""
    now = datetime(2026, 11, 1, 10, 0, 0)

    # Ativo antigo (com histórico de status) e ativo duplicado relançado no TOTVS
    old_asset = AssetModel(
        id=10,
        code="OLD001",
        register_number="004117",
        description="NOTEBOOK DELL",
        serial_number="SN-ABC-123",
        status_id=2,
        active=True,
        created_at=now,
        updated_at=now,
    )
    dup_asset = AssetModel(
        id=20,
        code="NEW001",
        register_number="4117",
        description="NOTEBOOK DELL",
        serial_number="SN-ABC-123",
        status_id=1,
        active=True,
        created_at=now,
        updated_at=now,
    )
    # Ativo único (não deve aparecer em --all-duplicates)
    unique_asset = AssetModel(
        id=30,
        code="UNIQ01",
        register_number="9999",
        description="MONITOR LG",
        status_id=1,
        active=True,
        created_at=now,
        updated_at=now,
    )
    # Dois ativos sem tombo (não devem ser agrupados como duplicados)
    no_tombo_1 = AssetModel(
        id=31,
        code="NOTMB1",
        register_number="",
        description="MOUSE 1",
        status_id=1,
        active=True,
        created_at=now,
        updated_at=now,
    )
    no_tombo_2 = AssetModel(
        id=32,
        code="NOTMB2",
        register_number="000",
        description="MOUSE 2",
        status_id=1,
        active=True,
        created_at=now,
        updated_at=now,
    )
    db_session.add_all([old_asset, dup_asset, unique_asset, no_tombo_1, no_tombo_2])
    db_session.flush()

    # Ambos possuem asset_status_history (FK NOT NULL!)
    db_session.add(AssetStatusHistoricModel(asset_id=10, status_id=2, created_at=now))
    db_session.add(AssetStatusHistoricModel(asset_id=20, status_id=1, created_at=now))

    # Ambos existem na tabela espelho assets_totvs (testa conflito UNIQUE em assets_totvs.code)
    db_session.add(AssetTOTVSModel(code="OLD001", type="NOTEBOOK", register_number="004117"))
    db_session.add(AssetTOTVSModel(code="NEW001", type="NOTEBOOK", register_number="4117"))
    db_session.commit()

    grouped, stats = reconcile.inspect_assets(session=db_session, all_duplicates=True)
    assert list(grouped.keys()) == ["4117"]
    assert stats["skipped_invalid_tombo"] == 2

    safe_actions, blocked = reconcile.plan_reconciliation(grouped)
    assert len(blocked) == 0
    assert len(safe_actions) == 1
    assert safe_actions[0]["target_id"] == 10
    assert safe_actions[0]["new_code"] == "NEW001"
    assert safe_actions[0]["remove_ids"] == [20]

    # Dry-run não altera nada
    reconcile.execute_reconciliation(safe_actions, execute=False, session=db_session)
    assert db_session.query(AssetModel).filter_by(id=20).first() is not None

    # Execute real aplica sem IntegrityError
    summary = reconcile.execute_reconciliation(safe_actions, execute=True, session=db_session)
    assert summary["assets_deleted"] == 1
    assert summary["assets_updated"] == 1
    assert summary["status_histories_deleted"] == 1
    assert summary["assets_totvs_deleted"] == 1

    kept = db_session.get(AssetModel, 10)
    assert kept is not None
    assert kept.code == "NEW001"
    assert db_session.get(AssetModel, 20) is None
    assert db_session.query(AssetTOTVSModel).filter_by(code="OLD001").first() is None
    assert db_session.query(AssetTOTVSModel).filter_by(code="NEW001").first() is not None


def test_blocks_agile_vs_totvs_tombo_collision(db_session):
    """Bloqueia quando um dos registros não está em assets_totvs (ex.: micro-ondas TOTVS x celular Agile)."""
    now = datetime(2026, 11, 1, 10, 0, 0)
    db_session.add_all(
        [
            AssetModel(
                id=201,
                code="5523",
                register_number="0000003376",
                description="MICROONDAS ELECTROLUX",
                serial_number="22804955",
                status_id=1,
                created_at=now,
                updated_at=now,
            ),
            AssetModel(
                id=202,
                code=None,
                register_number="000000003376",
                description="CELULAR SAMSUNG SMART",
                serial_number=None,
                status_id=2,
                created_at=now,
                updated_at=now,
            ),
            AssetTOTVSModel(code="5523", type="ELETRO", register_number="0000003376"),
        ]
    )
    db_session.commit()

    grouped, _ = reconcile.inspect_assets(session=db_session, all_duplicates=True)
    safe_actions, blocked = reconcile.plan_reconciliation(grouped)
    assert safe_actions == []
    assert len(blocked) == 1
    assert "Colisão de tombo Agile x TOTVS" in blocked[0]["reason"]


def test_backup_asset_tables(db_session, tmp_path):
    now = datetime(2026, 11, 1, 10, 0, 0)
    db_session.add(AssetModel(id=1, code="X1", register_number="1", status_id=1, created_at=now, updated_at=now))
    db_session.add(AssetTOTVSModel(code="X1", type="T"))
    db_session.commit()
    out = tmp_path / "bk.json"
    counts = reconcile.backup_asset_tables(str(out), session=db_session)
    assert counts == {"asset": 1, "asset_status_history": 0, "assets_totvs": 1}
    assert '"X1"' in out.read_text(encoding="utf-8")


def test_blocks_conflicting_serial_numbers(db_session):
    """Bloqueia reconciliação automática se os números de série forem divergentes."""
    now = datetime(2026, 11, 1, 10, 0, 0)
    db_session.add_all(
        [
            AssetModel(
                id=101,
                code="C101",
                register_number="5001",
                description="NOTEBOOK A",
                serial_number="SERIAL-AAA",
                status_id=1,
                created_at=now,
                updated_at=now,
            ),
            AssetModel(
                id=102,
                code="C102",
                register_number="5001",
                description="NOTEBOOK B",
                serial_number="SERIAL-BBB",
                status_id=1,
                created_at=now,
                updated_at=now,
            ),
            AssetTOTVSModel(code="C101", type="NOTEBOOK", register_number="5001"),
            AssetTOTVSModel(code="C102", type="NOTEBOOK", register_number="5001"),
        ]
    )
    db_session.commit()

    grouped, _ = reconcile.inspect_assets(session=db_session, all_duplicates=True)
    safe_actions, blocked = reconcile.plan_reconciliation(grouped)
    assert len(safe_actions) == 0
    assert len(blocked) == 1
    assert "Números de série divergentes" in blocked[0]["reason"]
