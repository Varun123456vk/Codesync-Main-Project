"""
Project Invitation database model using cryptographic SHA-256 single-use token hashes.
"""
import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import Column, String, DateTime, ForeignKey, Enum as SQLEnum, Text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import relationship

from app.db.database import Base
from app.models.user import MemberRole


class Invitation(Base):
    __tablename__ = "project_invitations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    assigned_project_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=False, default=list)
    invited_email = Column(String(255), nullable=False, index=True)
    invited_supabase_user_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    assigned_role = Column(
        SQLEnum(MemberRole, values_callable=lambda e: [m.value for m in e], name="memberrole"),
        default=MemberRole.EDITOR,
        nullable=False,
    )
    invitation_token_hash = Column(String(64), nullable=True, index=True)
    status = Column(String(20), nullable=False, default="pending")  # pending | accepted | declined | rejected | expired | revoked | cancelled
    invited_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    responded_at = Column(DateTime(timezone=True), nullable=True)
    email_delivery_status = Column(String(30), nullable=False, default="not_configured")
    email_provider = Column(String(40), nullable=True)
    email_provider_id = Column(String(120), nullable=True, index=True)
    email_delivery_error = Column(Text, nullable=True)
    email_sent_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    expires_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc) + timedelta(days=7),
    )

    project = relationship("Project", back_populates="invitations")
    workspace_owner = relationship("User", foreign_keys=[workspace_id])
    inviter = relationship("User", foreign_keys=[invited_by])

    @property
    def email(self) -> str:
        return self.invited_email

    @property
    def role(self) -> MemberRole:
        return self.assigned_role
