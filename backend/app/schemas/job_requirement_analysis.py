
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class JobSkillRequirement(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=100)
    importance: Literal["must_have", "good_to_have"]
    reason: str = Field(min_length=1, max_length=500)


class JobExperienceRequirement(BaseModel):
    minimum_years: int | None = Field(default=None, ge=0, le=60)
    maximum_years: int | None = Field(default=None, ge=0, le=60)
    relevant_experience: list[str] = Field(default_factory=list)
    entry_level: bool = False

    @model_validator(mode="after")
    def validate_range(self):
        if (
            self.minimum_years is not None
            and self.maximum_years is not None
            and self.minimum_years > self.maximum_years
        ):
            raise ValueError("Minimum experience cannot exceed maximum experience.")
        return self


class JobEducationRequirement(BaseModel):
    qualification: str = Field(min_length=1, max_length=200)
    field_of_study: str | None = None
    importance: Literal["required", "preferred"]
    reason: str = Field(min_length=1, max_length=500)


class JobRequirementResult(BaseModel):
    job_title: str = Field(min_length=1, max_length=200)
    role_summary: str = Field(min_length=10, max_length=2000)

    required_skills: list[JobSkillRequirement] = Field(default_factory=list)
    preferred_skills: list[JobSkillRequirement] = Field(default_factory=list)

    experience: JobExperienceRequirement

    education_requirements: list[JobEducationRequirement] = Field(
        default_factory=list
    )

    responsibilities: list[str] = Field(default_factory=list)
    must_have_criteria: list[str] = Field(default_factory=list)
    good_to_have_criteria: list[str] = Field(default_factory=list)

    technical_keywords: list[str] = Field(default_factory=list)
    domain_keywords: list[str] = Field(default_factory=list)


class JobRequirementAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    analysis_version: int
    source_hash: str
    requirement_data: JobRequirementResult
    model_name: str | None = None
    created_at: datetime


class JobRequirementAnalysisHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    analysis_version: int
    model_name: str | None = None
    created_at: datetime
