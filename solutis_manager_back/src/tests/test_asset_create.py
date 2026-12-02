"""Unit tests for AssetService.create_asset code normalization and uniqueness."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
import src.main  # noqa: F401 - register all SQLAlchemy mappers
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from src.asset.models import (
    AssetModel,
    AssetStatusModel,
    AssetTypeModel,
)
from src.asset.schemas import NewAssetSchema
from src.asset.service import AssetService
from src.database import Base


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    session.add(AssetTypeModel(id=10, code="0010", name="HEADSET", acronym="HAT"))
    session.add(AssetStatusModel(id=1, name="Disponível"))
    session.commit()
    try:
        with patch("src.asset.schemas.get_db_session", side_effect=SessionLocal):
            yield session
    finally:
        session.close()
        engine.dispose()


def _fake_user():
    return SimpleNamespace(id=1, username="tester")


def test_create_asset_normalizes_zeroed_code_without_register_number(db_session):
    """When an existing asset has code '0000000000', creating a new asset without
    registerNumber (even if a legacy client sends code='0000000000') must normalize
    code to None and succeed."""
    existing = AssetModel(
        code="0000000000",
        register_number="000000004593",
        description="HEADSET ANTIGO",
        value=200.0,
        active=True,
        by_agile=True,
        type_id=10,
    )
    db_session.add(existing)
    db_session.commit()

    service = AssetService()
    payload = NewAssetSchema(
        typeId="10",
        statusId="1",
        code="0000000000",
        registerNumber=None,
        description="HEADSET NOVO",
        value=250.0,
    )

    with patch("src.asset.service.service_log.set_log"):
        created = service.create_asset(payload, db_session, _fake_user())

    persisted = db_session.get(AssetModel, created.id)
    assert persisted is not None
    assert persisted.code is None
    assert created.register_number is not None


def test_create_asset_normalizes_blank_code_to_none(db_session):
    """Blank or whitespace-only code must be stored as None."""
    db_session.add(
        AssetModel(
            code="0000000001",
            register_number="0000000001",
            description="ATIVO BASE",
            value=100.0,
            active=True,
            by_agile=True,
            type_id=10,
        )
    )
    db_session.commit()

    service = AssetService()
    payload = NewAssetSchema(
        typeId="10",
        statusId="1",
        code="   ",
        registerNumber=None,
        description="HEADSET SEM CODIGO",
        value=150.0,
    )

    with patch("src.asset.service.service_log.set_log"):
        created = service.create_asset(payload, db_session, _fake_user())

    persisted = db_session.get(AssetModel, created.id)
    assert persisted is not None
    assert persisted.code is None


def test_create_asset_still_rejects_genuine_duplicate_code(db_session):
    """A genuine duplicate code with registerNumber must still raise HTTP 400."""
    existing = AssetModel(
        code="0000009999",
        register_number="0000009999",
        description="NOTEBOOK EXISTENTE",
        value=4000.0,
        active=True,
        by_agile=True,
        type_id=10,
    )
    db_session.add(existing)
    db_session.commit()

    service = AssetService()
    payload = NewAssetSchema(
        typeId="10",
        statusId="1",
        code="0000009999",
        registerNumber="0000008888",
        description="OUTRO ATIVO",
        value=3000.0,
    )

    with pytest.raises(HTTPException) as exc_info:
        service.create_asset(payload, db_session, _fake_user())

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == [
        {"field": "code", "error": "Este Código já existe."}
    ]
