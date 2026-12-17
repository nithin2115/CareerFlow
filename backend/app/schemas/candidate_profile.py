import phonenumbers

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    field_validator,
)

def normalize_phone_number(value: str | None) -> str | None:
    if value is None:
        return None

    value = value.strip()

    if not value:
        return None

    try:
        phone_number = phonenumbers.parse(value, None)
    except phonenumbers.NumberParseException:
        raise ValueError(
            "Enter a valid international phone number with country code."
        )

    if not phonenumbers.is_valid_number(phone_number):
        raise ValueError("Enter a valid phone number.")

    return phonenumbers.format_number(
        phone_number,
        phonenumbers.PhoneNumberFormat.E164,
    )


class CandidateProfileCreate(BaseModel):
    phone: str | None = Field(default=None, max_length=20)
    location: str | None = Field(default=None, max_length=150)
    professional_summary: str | None = None
    career_goal: str | None = None
    linkedin_url: HttpUrl | None = None
    github_url: HttpUrl | None = None
    portfolio_url: HttpUrl | None = None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        return normalize_phone_number(value)


class CandidateProfileUpdate(BaseModel):
    phone: str | None = Field(default=None, max_length=20)
    location: str | None = Field(default=None, max_length=150)
    professional_summary: str | None = None
    career_goal: str | None = None
    linkedin_url: HttpUrl | None = None
    github_url: HttpUrl | None = None
    portfolio_url: HttpUrl | None = None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        return normalize_phone_number(value)


class CandidateProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    phone: str | None
    location: str | None
    professional_summary: str | None
    career_goal: str | None
    linkedin_url: HttpUrl | None
    github_url: HttpUrl | None
    portfolio_url: HttpUrl | None
