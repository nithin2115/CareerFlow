from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.resume_quality_ai import ResumeQualityAIFeedback

ResumeSectionStatus = Literal[
    "complete",
    "incomplete",
    "missing",
    "needs_improvement",
    "not_applicable",
]
class ResumeSectionQuality(BaseModel):
    """Quality evaluation for one resume section."""

    model_config = ConfigDict(extra="forbid")

    status: ResumeSectionStatus
    issues: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)

class ResumeQualitySections(BaseModel):
    """Quality evaluation across all supported resume sections."""

    model_config = ConfigDict(extra="forbid")

    contact: ResumeSectionQuality
    professional_summary: ResumeSectionQuality
    skills: ResumeSectionQuality
    work_experience: ResumeSectionQuality
    education: ResumeSectionQuality
    projects: ResumeSectionQuality
    certifications: ResumeSectionQuality

class ResumeQualityCheckResponse(BaseModel):
    """Response returned by the resume quality-check endpoint."""

    model_config = ConfigDict(extra="forbid")

    resume_id: int = Field(gt=0)
    analysis_id: int = Field(gt=0)
    completeness_score: int = Field(ge=0, le=100)
    sections: ResumeQualitySections
    recommendations: list[str] = Field(default_factory=list)

    ai_feedback: ResumeQualityAIFeedback | None = None
    ai_feedback_status: Literal[
        "pending",
        "completed",
        "failed",
    ] = "pending"

    evaluated_at: datetime