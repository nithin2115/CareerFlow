from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

ATSSectionStatus = Literal[
    "recognized",
    "not_recognized",
    "ambiguous",
    "not_applicable",
]


class ATSSectionResult(BaseModel):
    """Recognition result for one standard resume section."""

    model_config = ConfigDict(extra="forbid")

    status: ATSSectionStatus
    detected_heading: str | None = None
    issues: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class ResumeATSSections(BaseModel):
    """Standard resume section recognition results."""

    model_config = ConfigDict(extra="forbid")

    contact: ATSSectionResult
    professional_summary: ATSSectionResult
    skills: ATSSectionResult
    work_experience: ATSSectionResult
    education: ATSSectionResult
    projects: ATSSectionResult
    certifications: ATSSectionResult


class ATSParsingChecks(BaseModel):
    """PDF text extraction and parsing diagnostics."""

    model_config = ConfigDict(extra="forbid")

    extraction_successful: bool
    total_pages: int = Field(ge=0)
    pages_with_text: int = Field(ge=0)
    text_length: int = Field(ge=0)
    reading_order_issues: list[str] = Field(default_factory=list)
    extraction_issues: list[str] = Field(default_factory=list)


class ResumeATSAnalysisResponse(BaseModel):
    """Response returned by the ATS readiness endpoint."""

    model_config = ConfigDict(extra="forbid")

    resume_id: int = Field(gt=0)
    analysis_id: int = Field(gt=0)
    ats_score: int = Field(ge=0, le=100)

    sections: ResumeATSSections
    parsing_checks: ATSParsingChecks

    recommendations: list[str] = Field(default_factory=list)

    ai_feedback: dict | None = None
    ai_feedback_status: Literal[
        "pending",
        "completed",
        "failed",
    ] = "pending"

    evaluated_at: datetime
