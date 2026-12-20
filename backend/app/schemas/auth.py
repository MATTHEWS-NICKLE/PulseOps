import uuid
from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field

UserRole = Literal["admin", "engineer", "viewer"]


class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    job_title: Optional[str] = Field(default="Site Reliability Engineer", max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    job_title: Optional[str] = None
    created_at: datetime


class UserUpdateRole(BaseModel):
    role: UserRole


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    job_title: Optional[str] = Field(default=None, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class NotificationPreferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    email_enabled: bool
    slack_enabled: bool
    critical_only: bool
    digest_frequency: str


class NotificationPreferenceUpdate(BaseModel):
    email_enabled: Optional[bool] = None
    slack_enabled: Optional[bool] = None
    critical_only: Optional[bool] = None
    digest_frequency: Optional[Literal["realtime", "hourly", "daily"]] = None


class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    description: Optional[str] = None
    on_call_email: Optional[EmailStr] = None


class TeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: Optional[str] = None
    on_call_email: Optional[str] = None
    created_at: datetime
