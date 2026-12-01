"""Controller functions for supplier-related operations."""

from typing import Any

from django.db.models import Model
from django.db.transaction import atomic
from django.utils import timezone
from src.api.v1.schemas.common import CamelSchema
from src.api.v1.schemas.suppliers import SupplierCreateIn, SupplierUpdateIn
from src.shared.models import Address, Contact
from src.supplier.models.domain import DomSupplierSituation
from src.supplier.models.supplier import (
    CompanyInformation,
    Contract,
    FiscalDetails,
    OrganizationalDetails,
    PaymentDetails,
    Supplier,
    SupplierSituation,
)


def _to_payload_dict(payload: Any) -> dict[str, Any]:
    """Normalize payloads coming from Ninja schemas or plain dictionaries."""
    if payload is None:
        return {}
    if isinstance(payload, dict):
        return payload

    model_dump = getattr(payload, "model_dump", None)
    if callable(model_dump):
        return model_dump(by_alias=False, exclude_none=True)

    dict_method = getattr(payload, "dict", None)
    if callable(dict_method):
        return dict_method(by_alias=False, exclude_none=True)

    raise TypeError(f"Unsupported payload type: {type(payload)!r}")


def _create_or_update_related(
    instance, attr_name: str, payload: CamelSchema | None, model_cls: type[Model]
):
    """Create or update a related object based on the provided payload."""
    if payload is None:
        return
    data = _to_payload_dict(payload)

    # Normalize empty date strings to None for date fields
    for field in model_cls._meta.fields:
        if field.get_internal_type() in ("DateField", "DateTimeField"):
            if field.name in data and data[field.name] == "":
                data[field.name] = None
            if field.name + "_id" in data and data[field.name + "_id"] == "":
                data[field.name + "_id"] = None

    related_obj = getattr(instance, attr_name, None)
    if related_obj:
        for key, value in data.items():
            if hasattr(model_cls, key + "_id") and not isinstance(value, Model):
                setattr(related_obj, key + "_id", value)
            else:
                setattr(related_obj, key, value)
        related_obj.save()
    else:
        create_kwargs = {}
        for key, value in data.items():
            if hasattr(model_cls, key + "_id") and not isinstance(value, Model):
                create_kwargs[key + "_id"] = value
            else:
                create_kwargs[key] = value
        related_obj = model_cls.objects.create(**create_kwargs)
        setattr(instance, attr_name, related_obj)


@atomic
def apply_supplier_payload(
    instance: Supplier | None,
    payload: SupplierCreateIn | SupplierUpdateIn,
) -> Supplier:
    """Persist supplier payload and nested objects."""
    supplier_data = _to_payload_dict(payload)
    situation_id = (
        supplier_data.pop("situation_id", None)
        or supplier_data.pop("situation", None)
        or supplier_data.pop("status_id", None)
        or supplier_data.pop("status", None)
    )

    nested = {
        "address": supplier_data.pop("address", None),
        "contact": supplier_data.pop("contact", None),
        "payment_details": supplier_data.pop("payment_details", None),
        "organizational_details": supplier_data.pop("organizational_details", None),
        "fiscal_details": supplier_data.pop("fiscal_details", None),
        "company_information": supplier_data.pop("company_information", None),
        "contract": supplier_data.pop("contract", None),
    }

    if instance is None:
        instance = Supplier.objects.create(**supplier_data)
    else:
        for key, value in supplier_data.items():
            if hasattr(Supplier, key + "_id") and not isinstance(value, Model):
                setattr(instance, key + "_id", value)
            else:
                setattr(instance, key, value)

    _create_or_update_related(instance, "address", nested["address"], Address)
    _create_or_update_related(instance, "contact", nested["contact"], Contact)
    _create_or_update_related(
        instance, "payment_details", nested["payment_details"], PaymentDetails
    )
    _create_or_update_related(
        instance,
        "organizational_details",
        nested["organizational_details"],
        OrganizationalDetails,
    )
    _create_or_update_related(
        instance, "fiscal_details", nested["fiscal_details"], FiscalDetails
    )
    _create_or_update_related(
        instance,
        "company_information",
        nested["company_information"],
        CompanyInformation,
    )
    _create_or_update_related(instance, "contract", nested["contract"], Contract)

    instance.save()

    if situation_id is not None:
        situation_status = None
        if isinstance(situation_id, int) or (
            isinstance(situation_id, str) and situation_id.isdigit()
        ):
            situation_status = DomSupplierSituation.objects.filter(
                pk=int(situation_id)
            ).first()
        elif isinstance(situation_id, str):
            situation_status = DomSupplierSituation.objects.filter(
                name__iexact=situation_id.strip()
            ).first()

        if situation_status:
            SupplierSituation.objects.filter(supplier=instance).exclude(
                status=situation_status
            ).delete()
            sit, _ = SupplierSituation.objects.get_or_create(
                supplier=instance, status=situation_status
            )
            sit.created_at = timezone.now()
            sit.updated_at = timezone.now()
            sit.save(update_fields=["created_at", "updated_at"])

    return instance


def serialize_supplier_list(instance: Supplier) -> dict[str, Any]:
    """Serialize supplier list item output in camelCase."""
    situation = instance.situation
    data: dict[str, Any] = {
        "id": instance.pk,
        "legalName": instance.legal_name,
        "taxId": instance.tax_id,
        "situation": {
            "status": {
                "name": situation.status.name if situation else None,
            }
        },
        "riskLevel": {
            "name": instance.risk_level.name if instance.risk_level else None,
        },
        "contract": {
            "contractStartDate": (
                instance.contract.contract_start_date.isoformat()
                if instance.contract and instance.contract.contract_start_date
                else None
            ),
            "contractEndDate": (
                instance.contract.contract_end_date.isoformat()
                if instance.contract and instance.contract.contract_end_date
                else None
            ),
        },
    }
    return data
