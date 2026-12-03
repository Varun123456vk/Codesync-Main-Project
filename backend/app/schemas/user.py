"""
Pydantic schemas for User profiles authenticated via Supabase Auth.
"""
from uuid import UUID
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    avatar_url: Optional[str] = None


class UserResponse(BaseModel):
    id: UUID
    supabase_user_id: UUID
    full_name: str
    name: str
    email: EmailStr
    username: str
    avatar_url: Optional[str] = None
    status: str = "Online"
    last_active: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}
