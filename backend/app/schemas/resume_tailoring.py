
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ResumeSectionSuggestion(BaseModel):
    """A job-specific suggestion for one resume section."""

    model_config = ConfigDict(extra="forbid")

    section: Literal[
        "professional_summary",
        "skills",
        "work_experience",
        "projects",
        "education",
        "certifications",
    ]

    current_content_summary: str | None = Field(
        default=None,
        max_length=500,
    )

    suggested_change: str = Field(
        min_length=10,
        max_length=1000,
    )

    reason: str = Field(
        min_length=10,
        max_length=500,
    )

    example_rewrite: str | None = Field(
        default=None,
        max_length=1000,
    )


class ResumeTailoringAction(BaseModel):
    """One prioritized action for tailoring a resume."""

    model_config = ConfigDict(extra="forbid")

    priority: Literal["high", "medium", "low"]

    action: str = Field(
        min_length=10,
        max_length=500,
    )

    reason: str = Field(
        min_length=10,
        max_length=500,
    )


class ResumeTailoringResult(BaseModel):
    """Structured AI-generated job-specific tailoring result."""

    model_config = ConfigDict(extra="forbid")

    overall_alignment_summary: str = Field(
        min_length=20,
        max_length=1500,
    )

    matching_skills: list[str] = Field(
        default_factory=list,
        max_length=30,
    )

    skills_not_evidenced: list[str] = Field(
        default_factory=list,
        max_length=30,
    )

    important_keywords: list[str] = Field(
        default_factory=list,
        max_length=30,
    )

    section_suggestions: list[ResumeSectionSuggestion] = Field(
        default_factory=list,
        max_length=15,
    )

    priority_actions: list[ResumeTailoringAction] = Field(
        default_factory=list,
        max_length=10,
    )


class ResumeTailoringResponse(BaseModel):
    """Response returned after saving a tailoring result."""

    id: int
    resume_id: int
    job_id: int
    analysis_id: int
    model_name: str
    tailoring_result: ResumeTailoringResult
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ResumeTailoringHistoryItem(BaseModel):
    """One item in a candidate's tailoring history."""

    id: int
    resume_id: int
    job_id: int
    analysis_id: int
    model_name: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
