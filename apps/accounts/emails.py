"""
Emails are sent through Django's mail API, so the provider is chosen by
settings.EMAIL_BACKEND alone (console in development, Resend in Module 04).
"""

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string


def send_password_reset_email(user, uid, token):
    context = {
        "user": user,
        "reset_url": f"{settings.FRONTEND_URL.rstrip('/')}/reset-password/{uid}/{token}/",
        "expiry_minutes": settings.PASSWORD_RESET_TIMEOUT // 60,
    }
    subject = render_to_string("accounts/emails/password_reset_subject.txt", context)
    # Django rejects email subjects that contain newlines.
    subject = "".join(subject.splitlines()).strip()
    body = render_to_string("accounts/emails/password_reset_body.txt", context)

    send_mail(subject, body, from_email=None, recipient_list=[user.email])
