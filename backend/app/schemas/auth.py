
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)


class RegisterRequest(BaseModel):
    username: str = Field(
        min_length=3,
        max_length=50,
    )

    name: str = Field(
        min_length=2,
        max_length=100,
    )

    email: EmailStr

    password: str = Field(
        min_length=8,
        max_length=128,
    )

    @field_validator("username", "name", mode="before")
    @classmethod
    def normalize_text_fields(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("username")
    @classmethod
    def validate_username(cls, value):
        if not value:
            raise ValueError("Username cannot be empty.")

        if any(char.isspace() for char in value):
            raise ValueError("Username cannot contain spaces.")

        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value


class RegisterResponse(BaseModel):
    id: int
    username: str
    name: str
    email: EmailStr
    role: str
    is_active: bool


class LoginRequest(BaseModel):
    username_or_email: str = Field(
        min_length=3,
        max_length=255,
    )

    password: str = Field(
        min_length=8,
        max_length=128,
    )

    @field_validator("username_or_email", mode="before")
    @classmethod
    def normalize_username_or_email(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value

class LoginResponse(BaseModel):
    access_token: str
    token_type: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    name: str
    email: EmailStr
    role: str
    is_active: bool
