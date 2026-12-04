"""
Pydantic schemas, input validators, and XSS-safe HTML sanitizer for Email Integrations.
OAuth access/refresh tokens are intentionally excluded from all response models.
"""
import base64
import html
import re
from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


EmailProviderName = Literal["gmail", "outlook"]

BLOCKED_ATTACHMENT_EXTENSIONS = {
    ".exe",
    ".bat",
    ".cmd",
    ".com",
    ".msi",
    ".scr",
    ".ps1",
    ".vbs",
    ".js",
    ".jar",
    ".dll",
    ".sh",
}
MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024  # 5 MB per attachment
MAX_TOTAL_ATTACHMENTS = 5
MAX_TOTAL_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB total


_SCRIPT_STYLE_RE = re.compile(
    r"<\s*(script|style|iframe|object|embed|form|meta|link|base|svg|math)[^>]*>.*?</\s*\1\s*>|"
    r"<\s*(script|iframe|object|embed|meta|link|base)[^>]*/?>",
    re.IGNORECASE | re.DOTALL,
)
_EVENT_HANDLER_RE = re.compile(r"\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.IGNORECASE)
_JS_URI_RE = re.compile(r"(href|src|action|formaction)\s*=\s*([\"'])\s*(javascript|vbscript|data):[^\"']*\2", re.IGNORECASE)


def sanitize_email_html(raw_html: Optional[str]) -> Optional[str]:
    """Strip active scripts, event handlers, embeds, and dangerous URI schemes from email HTML."""
    if not raw_html:
        return None
    cleaned = _SCRIPT_STYLE_RE.sub("", raw_html)
    cleaned = _EVENT_HANDLER_RE.sub("", cleaned)
    cleaned = _JS_URI_RE.sub(r'\1="#"', cleaned)
    return cleaned.strip()


def escape_plain_text_as_html(text: str) -> str:
    return "<pre style=\"font-family:inherit;white-space:pre-wrap;margin:0;\">" + html.escape(text) + "</pre>"


class EmailAttachmentInput(BaseModel):
    filename: str = Field(..., min_length=1, max_length=200)
    content_type: str = Field(default="application/octet-stream", max_length=120)
    content_base64: str = Field(..., min_length=1)

    @field_validator("filename")
    @classmethod
    def _validate_filename(cls, v: str) -> str:
        clean = re.sub(r"[\\/\x00-\x1f]", "_", v.strip())
        if not clean:
            raise ValueError("Attachment filename cannot be empty.")
        lower = clean.lower()
        for ext in BLOCKED_ATTACHMENT_EXTENSIONS:
            if lower.endswith(ext):
                raise ValueError(f"Attachment file type '{ext}' is blocked for security reasons.")
        return clean

    @field_validator("content_type")
    @classmethod
    def _validate_content_type(cls, v: str) -> str:
        clean = v.split(";")[0].strip().lower()
        if not re.match(r"^[a-z0-9.+_-]+/[a-z0-9.+_-]+$", clean):
            raise ValueError("Invalid attachment MIME type.")
        return clean

    def decoded_bytes(self) -> bytes:
        try:
            raw = base64.b64decode(self.content_base64, validate=True)
        except Exception as exc:
            raise ValueError(f"Invalid base64 encoding for attachment '{self.filename}'.") from exc
        if len(raw) > MAX_ATTACHMENT_BYTES:
            raise ValueError(f"Attachment '{self.filename}' exceeds 5 MB limit.")
        return raw


class EmailSendRequest(BaseModel):
    to: List[EmailStr] = Field(..., min_length=1, max_length=25)
    cc: List[EmailStr] = Field(default_factory=list, max_length=25)
    bcc: List[EmailStr] = Field(default_factory=list, max_length=25)
    subject: str = Field(..., min_length=1, max_length=300)
    text_body: Optional[str] = Field(default=None, max_length=200_000)
    html_body: Optional[str] = Field(default=None, max_length=500_000)
    attachments: List[EmailAttachmentInput] = Field(default_factory=list, max_length=MAX_TOTAL_ATTACHMENTS)

    @field_validator("subject")
    @classmethod
    def _validate_subject(cls, v: str) -> str:
        clean = re.sub(r"[\r\n]+", " ", v).strip()
        if not clean:
            raise ValueError("Email subject cannot be empty.")
        return clean


class EmailSendResponse(BaseModel):
    success: bool
    provider: EmailProviderName
    integration_id: UUID
    message_id: Optional[str] = None
    from_email: EmailStr
    to: List[EmailStr]
    sent_at: datetime
    detail: str


class EmailProviderAvailability(BaseModel):
    provider: EmailProviderName
    configured: bool
    missing_env_vars: List[str] = Field(default_factory=list)


class EmailIntegrationAccountResponse(BaseModel):
    id: UUID
    user_id: UUID
    provider: EmailProviderName
    email_address: EmailStr
    display_name: Optional[str] = None
    provider_user_id: Optional[str] = None
    scopes: List[str] = Field(default_factory=list)
    connection_status: str
    last_error: Optional[str] = None
    last_synced_at: Optional[datetime] = None
    connected_at: Optional[datetime] = None
    disconnected_at: Optional[datetime] = None
    token_expires_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class EmailIntegrationsListResponse(BaseModel):
    accounts: List[EmailIntegrationAccountResponse]
    providers: List[EmailProviderAvailability]
    encryption_configured: bool


class EmailOAuthStartResponse(BaseModel):
    provider: EmailProviderName
    authorization_url: str
    expires_at: datetime


class EmailProfileResponse(BaseModel):
    integration_id: UUID
    provider: EmailProviderName
    email_address: EmailStr
    display_name: Optional[str] = None
    provider_user_id: Optional[str] = None
    connection_status: str
    last_synced_at: Optional[datetime] = None


class EmailAttachmentMetadata(BaseModel):
    filename: str
    content_type: Optional[str] = None
    size_bytes: Optional[int] = None


class EmailMessageSummary(BaseModel):
    id: str
    thread_id: Optional[str] = None
    subject: str
    sender_name: Optional[str] = None
    sender_email: str
    to: List[str] = Field(default_factory=list)
    snippet: str = ""
    received_at: Optional[str] = None
    is_read: bool = True
    has_attachments: bool = False


class EmailInboxListResponse(BaseModel):
    integration_id: UUID
    provider: EmailProviderName
    email_address: EmailStr
    messages: List[EmailMessageSummary]
    next_page_token: Optional[str] = None
    result_size_estimate: Optional[int] = None
    synced_at: datetime


class EmailMessageDetailResponse(EmailMessageSummary):
    integration_id: UUID
    provider: EmailProviderName
    cc: List[str] = Field(default_factory=list)
    text_body: Optional[str] = None
    html_body: Optional[str] = None
    attachments: List[EmailAttachmentMetadata] = Field(default_factory=list)
