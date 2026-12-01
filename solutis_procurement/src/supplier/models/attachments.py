"""
Attachment model for supplier management in procurement service.
This model represents attachments related to suppliers, including file storage and metadata.
It includes fields for attachment type, file, description, and the supplier it is associated with.
"""

import os

from django.db import models
from src.shared.models import TimestampedModel
from src.supplier.models.domain import DomAttachmentType
from src.supplier.models.supplier import Supplier
from src.utils.upload import supplier_attachment_upload_path


class SupplierAttachment(TimestampedModel):
    """
    Model representing an attachment for a supplier.
    """

    attachment_type = models.ForeignKey(
        DomAttachmentType,
        on_delete=models.PROTECT,
        related_name="attachments",
        help_text="Tipo de Anexo",
    )
    file = models.FileField(
        upload_to=supplier_attachment_upload_path, help_text="Arquivo do Anexo"
    )
    description = models.TextField(
        blank=True, null=True, help_text="Descrição do Anexo"
    )

    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.CASCADE,
        related_name="attachments",
        help_text="Fornecedor relacionado ao anexo",
    )

    def __str__(self):
        return f"{self.attachment_type} - {self.description or 'No Description'}"

    @property
    def file_name(self):
        """Returns only the file name without the path."""
        if self.file:
            return os.path.basename(self.file.name)
        return None

    def get_file_url(self):
        """Returns the file URL if available."""
        if self.file:
            return self.file.url
        return None

    @property
    def storage_path(self):
        """Returns the full path of the file in storage."""
        if self.file:
            return self.file.path
        return None

    @property
    def is_completed_files(self):
        """Checks if all required files are uploaded."""
        supplier = self.supplier
        if supplier.type and "PRODUTO" in str(supplier.type.name).upper():
            return True

        excluded_ids = SupplierExcludedAttachmentType.objects.filter(
            supplier=supplier
        ).values_list("attachment_type_id", flat=True)

        needed_types = DomAttachmentType.objects.filter(
            models.Q(risk_level=supplier.risk_level, supplier__isnull=True)
            | models.Q(supplier=supplier)
        ).exclude(id__in=excluded_ids)

        needed_count = needed_types.count()
        if needed_count == 0:
            return True

        uploaded_count = (
            supplier.attachments.filter(attachment_type__in=needed_types)
            .values("attachment_type")
            .distinct()
            .count()
        )
        return uploaded_count >= needed_count

    class Meta(TimestampedModel.Meta):
        """
        Meta options for the SupplierAttachment model.
        """

        db_table = "supplier_attachment"
        verbose_name = "Anexo de Fornecedor"
        verbose_name_plural = "Anexos de Fornecedor"
        abstract = False
        unique_together = (
            "supplier",
            "attachment_type",
        )


class SupplierAttachmentHistory(TimestampedModel):
    """Model representing a historical version of a supplier attachment."""

    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.CASCADE,
        related_name="attachment_history",
        help_text="Fornecedor relacionado ao anexo historico",
    )
    attachment_type = models.ForeignKey(
        DomAttachmentType,
        on_delete=models.PROTECT,
        related_name="attachment_history",
        help_text="Tipo de Anexo",
    )
    file = models.FileField(
        upload_to=supplier_attachment_upload_path,
        help_text="Arquivo do Anexo",
    )
    description = models.TextField(
        blank=True,
        help_text="Descricao do Anexo",
    )
    source_attachment = models.ForeignKey(
        SupplierAttachment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="history_entries",
        help_text="Anexo atual que originou esta versao",
    )

    def __str__(self):
        return (
            f"Historico {self.attachment_type} - {self.description or 'No Description'}"
        )

    @property
    def file_name(self):
        """Returns only the file name without the path."""
        if self.file:
            return os.path.basename(self.file.name)
        return None

    @property
    def storage_path(self):
        """Returns the full path of the file in storage."""
        if self.file:
            return self.file.path
        return None

    class Meta(TimestampedModel.Meta):
        """Meta options for SupplierAttachmentHistory."""

        db_table = "supplier_attachment_history"
        verbose_name = "Historico de Anexo de Fornecedor"
        verbose_name_plural = "Historicos de Anexo de Fornecedor"
        abstract = False


class SupplierExcludedAttachmentType(TimestampedModel):
    """Model representing an attachment type excluded/exempted for a specific supplier."""

    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.CASCADE,
        related_name="excluded_attachment_types",
        help_text="Fornecedor para o qual o anexo não é exigido",
    )
    attachment_type = models.ForeignKey(
        DomAttachmentType,
        on_delete=models.CASCADE,
        related_name="exclusions",
        help_text="Tipo de anexo dispensado",
    )

    def __str__(self):
        return f"Dispensado: {self.supplier} - {self.attachment_type}"

    class Meta(TimestampedModel.Meta):
        """Meta options for SupplierExcludedAttachmentType."""

        db_table = "supplier_excluded_attachment_type"
        verbose_name = "Anexo Dispensado de Fornecedor"
        verbose_name_plural = "Anexos Dispensados de Fornecedor"
        abstract = False
        unique_together = (("supplier", "attachment_type"),)
