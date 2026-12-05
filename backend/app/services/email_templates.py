"""
Unified, responsive, email-client-compatible HTML + plain-text templates for CodeSync.
Uses inline CSS table layout with Terra palette (#FFFFFF card, #FAF6F0 neutral inset,
#4A7C59 primary accent, #242821 charcoal text). Zero JavaScript, external CSS, or tracking pixels.
"""
import html
from typing import Optional, Sequence, Tuple

from app.core.config import settings


def _render_codesync_email(
    *,
    preheader: str,
    title: str,
    greeting: str,
    reason_line: str,
    details: Sequence[Tuple[str, str]] = (),
    cta_label: Optional[str] = None,
    cta_url: Optional[str] = None,
    supporting_text: Optional[str] = None,
    security_note: Optional[str] = None,
) -> tuple[str, str]:
    """Render `(text_body, html_body)` using the single consistent CodeSync Terra layout."""
    reply_email = settings.effective_smtp_from_email
    from_name = (settings.SMTP_FROM_NAME or "CodeSync Team").strip()

    # Plain-text version
    text_lines = [
        greeting,
        "",
        reason_line,
        "",
    ]
    if details:
        for k, v in details:
            text_lines.append(f"{k}: {v}")
        text_lines.append("")
    if cta_label and cta_url:
        text_lines.append(f"{cta_label}: {cta_url}")
        text_lines.append("")
    if supporting_text:
        text_lines.append(supporting_text)
        text_lines.append("")
    if security_note:
        text_lines.append(security_note)
        text_lines.append("")
    text_lines.extend(
        [
            f"— {from_name}",
            f"Questions? Reply to {reply_email}",
        ]
    )
    text_body = "\n".join(text_lines)

    # HTML version (table-based, inline CSS, email-safe)
    safe_preheader = html.escape(preheader)
    safe_title = html.escape(title)
    safe_greeting = html.escape(greeting)
    safe_reason = html.escape(reason_line)
    safe_reply = html.escape(reply_email)
    safe_from_name = html.escape(from_name)

    details_rows_html = ""
    if details:
        rows = []
        for label, val in details:
            rows.append(
                '<tr>'
                '<td style="padding:7px 0;font-size:13px;color:#6F7169;width:38%;vertical-align:top;'
                'border-bottom:1px solid #EDE6DA;">'
                f"{html.escape(label)}"
                "</td>"
                '<td style="padding:7px 0;font-size:13px;color:#242821;font-weight:600;vertical-align:top;'
                'border-bottom:1px solid #EDE6DA;word-break:break-word;">'
                f"{html.escape(val)}"
                "</td>"
                "</tr>"
            )
        details_rows_html = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="margin:18px 0;background-color:#FAF6F0;border:1px solid #E6DED1;border-radius:12px;">'
            '<tr><td style="padding:14px 18px;">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'
            f"{''.join(rows)}"
            "</table>"
            "</td></tr></table>"
        )

    cta_html = ""
    if cta_label and cta_url:
        safe_cta_label = html.escape(cta_label)
        safe_cta_url = html.escape(cta_url, quote=True)
        cta_html = (
            '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:22px 0 18px 0;">'
            "<tr>"
            '<td align="center" bgcolor="#4A7C59" style="border-radius:10px;background-color:#4A7C59;">'
            f'<a href="{safe_cta_url}" target="_blank" '
            'style="display:inline-block;padding:13px 24px;font-family:Inter,Arial,sans-serif;'
            'font-size:14px;font-weight:600;color:#FFFFFF;text-decoration:none;border-radius:10px;">'
            f"{safe_cta_label}"
            "</a>"
            "</td>"
            "</tr>"
            "</table>"
        )

    supporting_html = (
        f'<p style="margin:0 0 14px 0;font-size:12.5px;line-height:1.55;color:#5C5E56;word-break:break-all;">'
        f"{html.escape(supporting_text)}</p>"
        if supporting_text
        else ""
    )
    security_html = (
        f'<div style="margin:16px 0 0 0;padding:12px 14px;background-color:#FAF6F0;border-left:3px solid #73A382;'
        f'border-radius:6px;font-size:12px;line-height:1.5;color:#5C5E56;">'
        f"{html.escape(security_note)}</div>"
        if security_note
        else ""
    )

    html_body = (
        "<!DOCTYPE html>"
        '<html lang="en">'
        '<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_title}</title></head>"
        '<body style="margin:0;padding:0;background-color:#F5F1EA;font-family:Inter,-apple-system,BlinkMacSystemFont,Segoe UI,Arial,sans-serif;color:#242821;">'
        f'<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;">{safe_preheader}</div>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#F5F1EA;padding:28px 14px;">'
        '<tr><td align="center">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:580px;background-color:#FFFFFF;border:1px solid #E6DED1;border-radius:16px;overflow:hidden;">'
        # Brand header
        '<tr><td style="padding:22px 28px;border-bottom:1px solid #EDE6DA;background-color:#FFFFFF;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'
        "<tr>"
        '<td style="font-size:18px;font-weight:700;color:#242821;letter-spacing:-0.01em;">'
        '<span style="display:inline-block;width:10px;height:10px;border-radius:999px;background-color:#4A7C59;margin-right:8px;vertical-align:middle;"></span>'
        "CodeSync"
        "</td>"
        '<td align="right" style="font-size:11px;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;color:#4A7C59;">'
        "Collaborative Cloud IDE"
        "</td>"
        "</tr>"
        "</table>"
        "</td></tr>"
        # Body content
        '<tr><td style="padding:28px;">'
        f'<h1 style="margin:0 0 14px 0;font-size:21px;line-height:1.3;font-weight:700;color:#242821;">{safe_title}</h1>'
        f'<p style="margin:0 0 12px 0;font-size:14.5px;line-height:1.6;color:#242821;">{safe_greeting}</p>'
        f'<p style="margin:0 0 8px 0;font-size:14px;line-height:1.6;color:#4E5149;">{safe_reason}</p>'
        f"{details_rows_html}"
        f"{cta_html}"
        f"{supporting_html}"
        f"{security_html}"
        "</td></tr>"
        # Footer
        '<tr><td style="padding:18px 28px;background-color:#FAF6F0;border-top:1px solid #EDE6DA;font-size:12px;line-height:1.5;color:#6F7169;">'
        f'<strong style="color:#242821;">{safe_from_name}</strong><br>'
        f'Need help? Reply to <a href="mailto:{safe_reply}" style="color:#4A7C59;text-decoration:none;">{safe_reply}</a>.'
        "</td></tr>"
        "</table>"
        "</td></tr></table>"
        "</body></html>"
    )
    return text_body, html_body


# A. Workspace / Project Invitation
def build_workspace_invitation_email(
    *,
    inviter_name: str,
    workspace_or_project_name: str,
    assigned_role: str,
    invite_url: str,
    expires_at_label: str = "In 7 days",
    recipient_greeting_name: Optional[str] = None,
) -> tuple[str, str, str]:
    subject = "You've been invited to collaborate on CodeSync"
    role_title = assigned_role.strip().title() or "Editor"
    greeting = f"Hello {recipient_greeting_name}," if recipient_greeting_name else "Hello,"
    text_body, html_body = _render_codesync_email(
        preheader=f"{inviter_name} invited you to collaborate on {workspace_or_project_name} as {role_title}.",
        title="You've been invited to collaborate on CodeSync",
        greeting=greeting,
        reason_line=(
            f"{inviter_name} has invited you to collaborate on "
            f"{workspace_or_project_name} inside CodeSync."
        ),
        details=[
            ("Workspace / Project", workspace_or_project_name),
            ("Invited By", inviter_name),
            ("Assigned Role", role_title),
            ("Invitation Expires", expires_at_label),
        ],
        cta_label="Accept Invitation",
        cta_url=invite_url,
        supporting_text=f"Secure invitation link: {invite_url}",
        security_note=(
            "This single-use invitation link grants access only after you sign in and explicitly confirm. "
            "If you were not expecting this invitation, you can safely ignore this email."
        ),
    )
    return subject, text_body, html_body


# B. Invitation Accepted
def build_invitation_accepted_email(
    *,
    owner_name: str,
    collaborator_name: str,
    collaborator_email: str,
    workspace_or_project_name: str,
    assigned_role: str,
    workspace_url: str,
) -> tuple[str, str, str]:
    subject = "Your CodeSync invitation was accepted"
    role_title = assigned_role.strip().title() or "Editor"
    text_body, html_body = _render_codesync_email(
        preheader=f"{collaborator_name} joined {workspace_or_project_name} on CodeSync.",
        title="Your CodeSync invitation was accepted",
        greeting=f"Hi {owner_name},",
        reason_line=(
            f"{collaborator_name} ({collaborator_email}) accepted your invitation "
            f"and successfully joined {workspace_or_project_name}."
        ),
        details=[
            ("Collaborator", f"{collaborator_name} ({collaborator_email})"),
            ("Workspace / Project", workspace_or_project_name),
            ("Assigned Role", role_title),
            ("Status", "Accepted & Active"),
        ],
        cta_label="Open Team Workspace",
        cta_url=workspace_url,
        security_note="You can update member permissions or revoke access anytime from Team Members.",
    )
    return subject, text_body, html_body


# C. Invitation Rejected or Cancelled
def build_invitation_rejected_or_cancelled_email(
    *,
    recipient_name: str,
    actor_email: str,
    workspace_or_project_name: str,
    assigned_role: str,
    outcome: str,  # "rejected" | "declined" | "cancelled" | "revoked"
    workspace_url: str,
) -> tuple[str, str, str]:
    role_title = assigned_role.strip().title() or "Editor"
    is_cancelled = outcome in ("cancelled", "revoked")
    if is_cancelled:
        subject = f"CodeSync invitation cancelled for {workspace_or_project_name}"
        title = "Workspace invitation cancelled"
        reason = (
            f"Your pending {role_title} invitation to {workspace_or_project_name} "
            f"was cancelled by the workspace owner."
        )
        status_text = "Cancelled"
        note = "The previous invitation link is no longer active."
    else:
        subject = f"Invitation rejected for {workspace_or_project_name} — CodeSync"
        title = "Your CodeSync invitation was rejected"
        reason = f"Your invitation to {actor_email} for {workspace_or_project_name} was rejected."
        status_text = "Rejected"
        note = "No workspace or project access was granted. You can invite another collaborator anytime."

    text_body, html_body = _render_codesync_email(
        preheader=reason,
        title=title,
        greeting=f"Hi {recipient_name},",
        reason_line=reason,
        details=[
            ("Workspace / Project", workspace_or_project_name),
            ("Account", actor_email),
            ("Role", role_title),
            ("Status", status_text),
        ],
        cta_label="View Team Workspace",
        cta_url=workspace_url,
        security_note=note,
    )
    return subject, text_body, html_body


# D. Project Collaboration Notification
def build_project_collaboration_email(
    *,
    recipient_name: str,
    shared_by_name: str,
    project_name: str,
    assigned_role: str,
    project_url: str,
) -> tuple[str, str, str]:
    role_title = assigned_role.strip().title() or "Editor"
    subject = f"{shared_by_name} shared {project_name} with you on CodeSync"
    text_body, html_body = _render_codesync_email(
        preheader=f"Open {project_name} in CodeSync ({role_title} permissions).",
        title="Project collaboration access granted",
        greeting=f"Hi {recipient_name},",
        reason_line=(
            f"{shared_by_name} shared {project_name} with you in CodeSync. "
            "You can now open the collaborative workspace directly."
        ),
        details=[
            ("Project Name", project_name),
            ("Shared By", shared_by_name),
            ("Permissions", role_title),
        ],
        cta_label="Open Project",
        cta_url=project_url,
        supporting_text=f"Direct project URL: {project_url}",
    )
    return subject, text_body, html_body


# E. Account & Security Notifications (non-auth-duplicating)
def build_account_notification_email(
    *,
    recipient_name: str,
    event_title: str,
    summary: str,
    details: Sequence[Tuple[str, str]] = (),
    cta_label: Optional[str] = None,
    cta_url: Optional[str] = None,
) -> tuple[str, str, str]:
    subject = f"CodeSync Notification: {event_title}"
    text_body, html_body = _render_codesync_email(
        preheader=summary,
        title=event_title,
        greeting=f"Hi {recipient_name},",
        reason_line=summary,
        details=details,
        cta_label=cta_label,
        cta_url=cta_url,
        security_note="If you did not recognize this workspace activity, review your Settings and Team Members immediately.",
    )
    return subject, text_body, html_body
