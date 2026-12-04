"""
Pydantic schemas for User profiles authenticated via Supabase Auth.
"""
from uuid import UUID
from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, EmailStr, Field


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=100)
    avatar_url: Optional[str] = Field(default=None, max_length=500)
    preferences: Optional[Dict[str, Any]] = None


class UserResponse(BaseModel):
    id: UUID
    supabase_user_id: UUID
    full_name: str
    name: str
    email: EmailStr
    username: str
    avatar_url: Optional[str] = None
    preferences: Dict[str, Any] = {}
    status: str = "Offline"
    last_active: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}
