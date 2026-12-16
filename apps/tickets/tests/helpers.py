"""Shared setup for the ticket tests."""

import io
import shutil
import tempfile
import zipfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import override_settings

from apps.organizations.tests.helpers import TenantAPITestCase

from ..models import Ticket
from ..services import allocate_ticket_number

PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def office_file(main_part):
    """A minimal DOCX (word/document.xml) or XLSX (xl/workbook.xml) package."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as package:
        package.writestr("[Content_Types].xml", "<Types/>")
        package.writestr(main_part, "<document/>")
    return buffer.getvalue()


def upload(name="report.pdf", content=PDF, content_type="application/pdf"):
    return SimpleUploadedFile(name, content, content_type=content_type)


def organization_url(organization, suffix=""):
    return f"/api/v1/organizations/{organization.slug}/{suffix}"


def public_url(organization, suffix=""):
    return f"/api/v1/public/{organization.slug}/{suffix}"


class TicketTestCase(TenantAPITestCase):
    """
    The organisations and members of TenantAPITestCase, plus ticket creation.
    Each test stores uploaded files in its own temporary MEDIA_ROOT, removed
    afterwards.
    """

    def setUp(self):
        super().setUp()
        self.media_root = tempfile.mkdtemp(prefix="deskflow-test-media-")
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        self.enterContext(override_settings(MEDIA_ROOT=self.media_root))

    def create_ticket(self, customer=None, **fields):
        customer = customer or self.abc_customer
        fields.setdefault("subject", "Cannot log in")
        fields.setdefault("description", "The login page keeps reloading.")
        with transaction.atomic():
            number = allocate_ticket_number(customer.organization)
            return Ticket.objects.create(
                organization=customer.organization, number=number, customer=customer, **fields
            )

    def stored_files(self):
        """Paths of every file under the temporary MEDIA_ROOT."""
        root = Path(self.media_root)
        return sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())
