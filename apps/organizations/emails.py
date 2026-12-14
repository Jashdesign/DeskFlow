from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string


def send_verification_email(membership, token):
    context = {
        "user": membership.user,
        "organization": membership.organization,
        "verification_url": f"{settings.FRONTEND_URL.rstrip('/')}/verify-email/{token}/",
        "expiry_hours": settings.EMAIL_VERIFICATION_TIMEOUT // 3600,
    }
    _send("verify_email", context, membership.user.email)


def send_invitation_email(invitation, token):
    context = {
        "invitation": invitation,
        "organization": invitation.organization,
        "invited_by": invitation.invited_by,
        "accept_url": f"{settings.FRONTEND_URL.rstrip('/')}/accept-invitation/{token}/",
        "expiry_hours": settings.INVITATION_TIMEOUT // 3600,
    }
    _send("invitation", context, invitation.email)


def _send(template_name, context, recipient):
    subject = render_to_string(f"organizations/emails/{template_name}_subject.txt", context)
    # Django rejects email subjects that contain newlines.
    subject = "".join(subject.splitlines()).strip()
    body = render_to_string(f"organizations/emails/{template_name}_body.txt", context)

    send_mail(subject, body, from_email=None, recipient_list=[recipient])
