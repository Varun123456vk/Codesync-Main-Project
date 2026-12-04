"""
Abstract base provider interface and shared normalized result models for CodeSync Email Integrations.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class OAuthTokenSet:
    access_token: str
    refresh_token: Optional[str]
    expires_at: Optional[datetime]
    scopes: List[str] = field(default_factory=list)
    token_type: str = "Bearer"


@dataclass
class EmailProviderProfile:
    email_address: str
    display_name: Optional[str]
    provider_user_id: Optional[str]


@dataclass
class DecodedAttachment:
    filename: str
    content_type: str
    data: bytes


@dataclass
class OutgoingEmailPayload:
    from_email: str
    from_name: Optional[str]
    to: List[str]
    cc: List[str]
    bcc: List[str]
    subject: str
    text_body: Optional[str]
    html_body: Optional[str]
    attachments: List[DecodedAttachment] = field(default_factory=list)


@dataclass
class ProviderSendResult:
    provider_message_id: Optional[str]
    sent_at: datetime


@dataclass
class ProviderAttachmentMeta:
    filename: str
    content_type: Optional[str] = None
    size_bytes: Optional[int] = None


@dataclass
class ProviderMessageSummary:
    id: str
    thread_id: Optional[str]
    subject: str
    sender_name: Optional[str]
    sender_email: str
    to: List[str]
    snippet: str
    received_at: Optional[str]
    is_read: bool
    has_attachments: bool = False


@dataclass
class ProviderInboxPage:
    messages: List[ProviderMessageSummary]
    next_page_token: Optional[str] = None
    result_size_estimate: Optional[int] = None


@dataclass
class ProviderMessageDetail:
    id: str
    thread_id: Optional[str]
    subject: str
    sender_name: Optional[str]
    sender_email: str
    to: List[str]
    cc: List[str]
    snippet: str
    received_at: Optional[str]
    is_read: bool
    text_body: Optional[str]
    html_body: Optional[str]
    has_attachments: bool = False
    attachments: List[ProviderAttachmentMeta] = field(default_factory=list)


class ProviderAuthError(Exception):
    """Raised when OAuth credentials are invalid, expired, or revoked by provider."""

    def __init__(self, message: str, *, status_code: int = 401, connection_status: str = "expired") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.connection_status = connection_status


class ProviderRequestError(Exception):
    """Raised when an upstream mail provider returns an unexpected error."""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class EmailProviderClient(ABC):
    """Unified async interface implemented by GmailProviderClient and OutlookProviderClient."""

    provider_name: str
    required_scopes: List[str]

    @abstractmethod
    def is_configured(self) -> tuple[bool, List[str]]:
        """Return `(configured, missing_env_var_names)`."""

    @abstractmethod
    def build_authorization_url(self, *, state: str, code_challenge: str) -> str:
        """Build the provider's OAuth 2.0 authorization code redirect URL."""

    @abstractmethod
    async def connect_account(self, *, code: str, code_verifier: str) -> tuple[OAuthTokenSet, EmailProviderProfile]:
        """Exchange authorization code for OAuth tokens and fetch the verified profile."""

    @abstractmethod
    async def disconnect_account(self, *, access_token: Optional[str], refresh_token: Optional[str]) -> None:
        """Best-effort revocation with the OAuth provider upon user disconnect."""

    @abstractmethod
    async def get_profile(self, *, access_token: str) -> EmailProviderProfile:
        """Fetch live user email identity from the provider."""

    @abstractmethod
    async def send_email(self, *, access_token: str, payload: OutgoingEmailPayload) -> ProviderSendResult:
        """Send an email directly via the provider's authenticated mail API."""

    @abstractmethod
    async def list_messages(
        self,
        *,
        access_token: str,
        limit: int = 20,
        page_token: Optional[str] = None,
        query: Optional[str] = None,
    ) -> ProviderInboxPage:
        """Retrieve a paginated list of inbox message summaries."""

    @abstractmethod
    async def get_message(self, *, access_token: str, message_id: str) -> ProviderMessageDetail:
        """Retrieve a single email's content and attachment metadata."""

    @abstractmethod
    async def refresh_access_token(self, *, refresh_token: str) -> OAuthTokenSet:
        """Exchange a stored refresh token for a fresh access token set."""

    async def validate_connection(self, *, access_token: str) -> EmailProviderProfile:
        """Verify connection liveness by calling get_profile."""
        return await self.get_profile(access_token=access_token)
