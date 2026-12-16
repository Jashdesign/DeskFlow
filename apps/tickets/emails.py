from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string


def send_ticket_submission_email(submission, token):
    organization = submission.organization
    context = {
        "organization": organization,
        "confirm_url": f"{organization.portal_url.rstrip('/')}/confirm-request/{token}/",
        "expiry_hours": settings.TICKET_SUBMISSION_TIMEOUT // 3600,
    }
    subject = render_to_string("tickets/emails/ticket_submission_subject.txt", context)
    # Django rejects email subjects that contain newlines.
    subject = "".join(subject.splitlines()).strip()
    body = render_to_string("tickets/emails/ticket_submission_body.txt", context)

    send_mail(subject, body, from_email=None, recipient_list=[submission.email])
