import re
from unittest import mock

from django.db import DatabaseError

from apps.organizations.models import MembershipRole

from ..models import Ticket, TicketAttachment, TicketComment, TicketStatus
from .helpers import PDF, PNG, TicketTestCase, office_file, organization_url, public_url, upload

DOCX = office_file("word/document.xml")
XLSX = office_file("xl/workbook.xml")
STORED_NAME = re.compile(r"^ticket_attachments/\d+/[0-9a-f]{32}\.[a-z]+$")


def tampered(package, changes):
    """``package`` with bytes of its first central directory entry replaced, as in a crafted upload."""
    content = bytearray(package)
    entry = content.find(b"PK\x01\x02")
    for offset, value in changes.items():
        content[entry + offset] = value
    return bytes(content)


class AttachmentUploadTests(TicketTestCase):
    def setUp(self):
        super().setUp()
        self.authenticate(self.abc_customer.user)

    def create_ticket_with(self, *files):
        return self.client.post(
            public_url(self.abc, "tickets/"),
            {"subject": "Broken", "description": "See attached.", "attachments": list(files)},
            format="multipart",
        )

    def test_files_are_stored_under_random_names_with_trusted_metadata(self):
        response = self.create_ticket_with(
            upload("../../Q3 report (final).pdf", PDF, "text/html"),
            upload("budget.XLSX", XLSX, "application/octet-stream"),
        )

        self.assertEqual(response.status_code, 201, response.content)
        ticket = Ticket.objects.get()
        attachments = list(ticket.attachments.order_by("pk"))
        self.assertEqual(
            [(a.original_name, a.content_type, a.size, a.comment, a.uploaded_by) for a in attachments],
            [
                ("Q3_report_final.pdf", "application/pdf", len(PDF), None, self.abc_customer),
                ("budget.XLSX", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", len(XLSX),
                 None, self.abc_customer),
            ],
        )
        for attachment in attachments:
            self.assertRegex(attachment.file.name, STORED_NAME)
            self.assertTrue(attachment.file.name.startswith(f"ticket_attachments/{self.abc.pk}/"))
        self.assertEqual(len(self.stored_files()), 2)
        self.assertEqual(
            [a["original_name"] for a in response.json()["attachments"]], ["Q3_report_final.pdf", "budget.XLSX"]
        )

    def test_every_allowed_type_is_accepted(self):
        jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 16
        files = [
            ("a.pdf", PDF), ("b.png", PNG), ("c.jpg", jpeg), ("d.jpeg", jpeg), ("e.gif", b"GIF89a" + b"\x00" * 8),
            ("f.txt", "Grüße, plain text".encode()), ("g.csv", b"id,name\n1,Ann\n"), ("h.docx", DOCX), ("i.xlsx", XLSX),
        ]
        ticket = self.create_ticket(self.abc_customer)
        url = public_url(self.abc, f"tickets/{ticket.number}/comments/")
        for start in range(0, len(files), 5):
            batch = [upload(name, content) for name, content in files[start:start + 5]]
            response = self.client.post(url, {"body": "Files", "attachments": batch}, format="multipart")
            self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(TicketAttachment.objects.count(), len(files))

    def test_disallowed_or_disguised_files_are_rejected(self):
        cases = [
            ("setup.exe", b"MZ\x90\x00"),
            ("page.html", b"<script>alert(1)</script>"),
            ("no_extension", PDF),
            ("fake.pdf", b"<html><script>alert(1)</script></html>"),
            ("fake.png", PDF),
            ("fake.jpg", PNG),
            ("fake.gif", b"GIF90a"),
            ("binary.txt", b"MZ\x00\x00\x90"),
            ("archive.docx", office_file("other/file.xml")),
            ("sheet.docx", XLSX),
            ("plain.xlsx", b"not a zip file"),
            ("empty.pdf", b""),
            # Crafted archives on which zipfile raises other errors than BadZipFile.
            # In a central directory entry, byte 6 is the version needed to
            # extract, byte 9 holds the UTF-8 name flag and the name starts at 46.
            ("future.xlsx", tampered(XLSX, {6: 100})),
            ("bad_name.docx", tampered(DOCX, {9: 0x08, 46: 0xFF})),
        ]
        for name, content in cases:
            with self.subTest(name=name):
                response = self.create_ticket_with(upload(name, content))
                self.assertEqual(response.status_code, 400)
                self.assertEqual(list(response.json()["attachments"]), ["0"])
        self.assertFalse(Ticket.objects.exists())
        self.assertEqual(self.stored_files(), [])

    def test_size_and_count_limits(self):
        too_big = upload("big.txt", b"a" * (10 * 1024 * 1024 + 1))
        response = self.create_ticket_with(upload("ok.pdf"), too_big)
        self.assertEqual(response.json(), {"attachments": {"1": ["Files can be at most 10 MB."]}})

        response = self.create_ticket_with(*(upload(f"{n}.pdf") for n in range(6)))
        self.assertEqual(response.json(), {"attachments": ["Attach at most 5 files."]})

        exactly_max = upload("max.txt", b"a" * (10 * 1024 * 1024))
        self.assertEqual(self.create_ticket_with(exactly_max).status_code, 201)

    def test_anonymous_requests_cannot_upload(self):
        self.client.credentials()
        self.assertEqual(self.create_ticket_with(upload()).status_code, 401)
        # The visitor form doesn't take files at all.
        response = self.client.post(
            public_url(self.abc, "ticket-submissions/"),
            {"email": "v@example.com", "first_name": "V", "last_name": "W", "subject": "S", "description": "D",
             "attachments": [upload()]},
            format="multipart",
        )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(self.stored_files(), [])


class AttachmentCleanupTests(TicketTestCase):
    """Files stored before a failed transaction must not be left behind."""

    def test_failed_ticket_creation_removes_its_files(self):
        self.authenticate(self.abc_customer.user)
        real_save = TicketAttachment.save
        calls = []

        def fail_on_second_file(attachment, *args, **kwargs):
            calls.append(attachment.file.name)
            if len(calls) == 2:
                raise DatabaseError("simulated failure")
            return real_save(attachment, *args, **kwargs)

        with mock.patch.object(TicketAttachment, "save", fail_on_second_file), self.assertRaises(DatabaseError):
            self.client.post(
                public_url(self.abc, "tickets/"),
                {"subject": "S", "description": "D", "attachments": [upload("a.pdf"), upload("b.pdf")]},
                format="multipart",
            )

        self.assertEqual(len(calls), 2)  # both files had been written
        self.assertEqual(self.stored_files(), [])
        self.assertFalse(Ticket.objects.exists())
        self.assertFalse(TicketAttachment.objects.exists())

    def test_failed_comment_removes_its_files(self):
        ticket = self.create_ticket()
        self.authenticate(self.abc_agent.user)

        # The ticket's activity time is saved last, after the files.
        with mock.patch.object(Ticket, "save", side_effect=DatabaseError("simulated failure")), \
                self.assertRaises(DatabaseError):
            self.client.post(
                organization_url(self.abc, f"tickets/{ticket.number}/comments/"),
                {"body": "Logs attached", "attachments": [upload("log.txt", b"log")]},
                format="multipart",
            )

        self.assertEqual(self.stored_files(), [])
        self.assertFalse(TicketComment.objects.exists())
        self.assertFalse(TicketAttachment.objects.exists())


class AttachmentDownloadTests(TicketTestCase):
    def setUp(self):
        super().setUp()
        self.ticket = self.create_ticket(status=TicketStatus.OPEN)
        self.authenticate(self.abc_customer.user)
        self.client.post(
            public_url(self.abc, f"tickets/{self.ticket.number}/comments/"),
            {"body": "Screenshot", "attachments": [upload("screen.png", PNG, "image/png")]},
            format="multipart",
        )
        self.authenticate(self.abc_agent.user)
        self.client.post(
            organization_url(self.abc, f"tickets/{self.ticket.number}/comments/"),
            {"body": "Internal", "is_internal": True, "attachments": [upload("internal notes.txt", b"SECRET")]},
            format="multipart",
        )
        self.public_file = TicketAttachment.objects.get(original_name="screen.png")
        self.internal_file = TicketAttachment.objects.get(original_name="internal_notes.txt")

    def staff_url(self, attachment, organization=None):
        return organization_url(organization or self.abc, f"tickets/{self.ticket.number}/attachments/{attachment.pk}/")

    def customer_url(self, attachment, number=None):
        return public_url(self.abc, f"tickets/{number or self.ticket.number}/attachments/{attachment.pk}/")

    def test_staff_download_any_file_as_an_attachment(self):
        response = self.client.get(self.staff_url(self.internal_file))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"SECRET")
        self.assertEqual(response["Content-Type"], "text/plain")
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="internal_notes.txt"')
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_customers_download_only_public_files_of_their_own_tickets(self):
        self.authenticate(self.abc_customer.user)

        response = self.client.get(self.customer_url(self.public_file))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), PNG)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertEqual(self.client.get(self.customer_url(self.internal_file)).status_code, 404)

        other_ticket = self.create_ticket(self.add_member(self.abc, "dave@abc.com", MembershipRole.CUSTOMER))
        self.assertEqual(self.client.get(self.customer_url(self.public_file, other_ticket.number)).status_code, 404)

        self.authenticate(self.add_member(self.abc, "eve@abc.com", MembershipRole.CUSTOMER).user)
        self.assertEqual(self.client.get(self.customer_url(self.public_file)).status_code, 404)

    def test_files_cannot_be_reached_from_another_organisation_or_anonymously(self):
        self.authenticate(self.xyz_admin.user)
        self.assertEqual(self.client.get(self.staff_url(self.public_file)).status_code, 403)
        xyz_ticket = self.create_ticket(self.add_member(self.xyz, "c@xyz.com", MembershipRole.CUSTOMER))
        # Same ticket number in XYZ, but ABC's attachment ID doesn't belong to it.
        self.assertEqual(xyz_ticket.number, self.ticket.number)
        self.assertEqual(self.client.get(self.staff_url(self.public_file, organization=self.xyz)).status_code, 404)

        self.client.credentials()
        self.assertEqual(self.client.get(self.staff_url(self.public_file)).status_code, 401)
        self.assertEqual(self.client.get(self.customer_url(self.public_file)).status_code, 401)
        # There is no public media URL.
        self.assertEqual(self.client.get(f"/media/{self.public_file.file.name}").status_code, 404)

    def test_missing_file_is_a_clean_404(self):
        self.public_file.file.storage.delete(self.public_file.file.name)

        response = self.client.get(self.staff_url(self.public_file))

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "This file is no longer available."})
