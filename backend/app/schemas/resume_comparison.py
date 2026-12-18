from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

ComparisonType = Literal[
    "different_resumes",
    "historical_analyses",
]

class ResumeEntryChange(BaseModel):
    """One added, removed, or modified experience/project entry."""

    model_config = ConfigDict(extra="forbid")

    change_type: Literal["added", "removed", "changed"]

    old_entry: dict[str, Any] | None = None
    new_entry: dict[str, Any] | None = None


class ResumeSkillsComparison(BaseModel):
    """Skill differences between two resume analyses."""

    model_config = ConfigDict(extra="forbid")

    added: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)
    unchanged: list[str] = Field(default_factory=list)


class ResumeScoreComparison(BaseModel):
    """Comparison of stored ATS or quality scores."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["available", "unavailable"]
    old_score: int | None = Field(default=None, ge=0, le=100)
    new_score: int | None = Field(default=None, ge=0, le=100)
    difference: int | None = None


class ResumeComparisonResult(BaseModel):
    """Deterministic comparison result. No AI-generated conclusions."""

    model_config = ConfigDict(extra="forbid")

    comparison_type: ComparisonType

    old_resume_id: int
    new_resume_id: int

    old_analysis_id: int
    new_analysis_id: int

    old_analysis_version: int
    new_analysis_version: int

    skills: ResumeSkillsComparison

    experience_changes: list[ResumeEntryChange] = Field(
        default_factory=list
    )

    project_changes: list[ResumeEntryChange] = Field(
        default_factory=list
    )

    ats_score: ResumeScoreComparison
    quality_score: ResumeScoreComparison


class ResumeComparisonAISummary(BaseModel):
    """AI explanation of already-calculated comparison results."""

    model_config = ConfigDict(extra="forbid")

    overall_summary: str = Field(min_length=20, max_length=1500)

    key_improvements: list[str] = Field(
        default_factory=list,
        max_length=10,
    )

    remaining_gaps: list[str] = Field(
        default_factory=list,
        max_length=10,
    )

    recommendations: list[str] = Field(
        default_factory=list,
        max_length=10,
    )


class ResumeComparisonResponse(BaseModel):
    """Complete saved comparison returned to the candidate."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    old_resume_id: int
    new_resume_id: int
    old_analysis_id: int
    new_analysis_id: int

    comparison_result: ResumeComparisonResult

    ai_summary: ResumeComparisonAISummary | None = None

    ai_summary_status: Literal[
        "pending",
        "completed",
        "failed",
    ]

    model_name: str | None = None
    created_at: datetime


class ResumeComparisonHistoryItem(BaseModel):
    """Metadata for one previously saved comparison."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    old_resume_id: int
    new_resume_id: int
    old_analysis_id: int
    new_analysis_id: int
    ai_summary_status: Literal[
        "pending",
        "completed",
        "failed",
    ]
    created_at: datetime
