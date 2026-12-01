"""Attachment schemas for Ninja v1."""

from typing import Literal

from pydantic import AliasChoices, Field
from src.api.v1.schemas.common import CamelSchema
from src.supplier.models.attachments import (
    SupplierAttachment,
    SupplierAttachmentHistory,
)


class AttachmentUploadIn(CamelSchema):
    """Payload for supplier attachment upload."""

    supplier: int
    attachment_type: int
    description: str | None = None


class AttachmentOut(CamelSchema):
    """Serialized supplier attachment."""

    id: int
    attachment_type_id: int
    attachment_type_name: str
    file_name: str | None = None
    description: str | None = None


class AttachmentVersionOut(CamelSchema):
    """Serialized attachment version (current or historical)."""

    id: int
    download_id: int
    source: Literal["current", "history"]
    attachment_type_id: int
    attachment_type_name: str
    file_name: str | None = None
    description: str | None = None
    is_current: bool
    uploaded_at: str


class AttachmentTypeOut(CamelSchema):
    """Serialized attachment type."""

    id: int
    name: str
    risk_level: int | None = None
    supplier_id: int | None = None


class AttachmentTypeCreateIn(CamelSchema):
    """Payload to create an attachment type."""

    name: str
    risk_level: int | None = None
    supplier_id: int | None = Field(
        default=None,
        validation_alias=AliasChoices("supplier", "supplier_id", "supplierId"),
    )


class AttachmentTypePatchIn(CamelSchema):
    """Payload to partially update an attachment type."""

    name: str | None = None
    risk_level: int | None = None


def serialize_attachment(instance: SupplierAttachment) -> dict:
    """Map a SupplierAttachment model into API output format."""
    return AttachmentOut(
        id=instance.id,
        attachment_type_id=instance.attachment_type_id,
        attachment_type_name=instance.attachment_type.name,
        file_name=instance.file_name,
        description=instance.description,
    ).model_dump(by_alias=True)


def serialize_attachment_version(
    instance: SupplierAttachment | SupplierAttachmentHistory,
    *,
    is_current: bool,
) -> dict:
    """Map current or historical attachment model into versioned API output format."""
    return AttachmentVersionOut(
        id=instance.id,
        download_id=instance.id,
        source="current" if is_current else "history",
        attachment_type_id=instance.attachment_type_id,
        attachment_type_name=instance.attachment_type.name,
        file_name=instance.file_name,
        description=instance.description,
        is_current=is_current,
        uploaded_at=instance.created_at.isoformat(),
    ).model_dump(by_alias=True)
