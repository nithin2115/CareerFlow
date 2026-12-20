
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class SkillMatchItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    matched: bool
    category: str | None = None
    importance: Literal["must_have", "good_to_have"]
    reason: str | None = None


class ExperienceMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    required_min_years: float | None = None
    required_max_years: float | None = None
    candidate_years: float | None = None
    status: Literal[
        "meets_requirement",
        "partially_meets",
        "below_requirement",
        "not_assessed",
    ] = "not_assessed"
    explanation: str | None = None


class EducationMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "meets_requirement",
        "partially_meets",
        "does_not_meet",
        "not_assessed",
    ] = "not_assessed"
    candidate_qualification: str | None = None
    required_qualification: str | None = None
    candidate_field_of_study: str | None = None
    required_field_of_study: str | None = None
    explanation: str | None = None


class MatchScoreBreakdown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    required_skills_score: float = Field(ge=0, le=100)
    preferred_skills_score: float = Field(ge=0, le=100)
    experience_score: float = Field(ge=0, le=100)
    education_score: float = Field(ge=0, le=100)


class ResumeJobMatchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overall_match_score: float = Field(ge=0, le=100)

    score_breakdown: MatchScoreBreakdown

    matching_required_skills: list[SkillMatchItem] = Field(
        default_factory=list
    )
    missing_required_skills: list[SkillMatchItem] = Field(
        default_factory=list
    )
    matching_preferred_skills: list[SkillMatchItem] = Field(
        default_factory=list
    )
    missing_preferred_skills: list[SkillMatchItem] = Field(
        default_factory=list
    )

    experience_match: ExperienceMatch = Field(
        default_factory=ExperienceMatch
    )
    education_match: EducationMatch = Field(
        default_factory=EducationMatch
    )

    strengths: list[str] = Field(default_factory=list)
    improvement_areas: list[str] = Field(default_factory=list)


class ResumeJobMatchAIExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    strengths: list[str] = Field(default_factory=list)
    improvement_areas: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class ResumeJobMatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resume_id: int
    job_id: int
    analysis_id: int
    job_requirement_analysis_id: int

    match_result: ResumeJobMatchResult
    ai_explanation: ResumeJobMatchAIExplanation | None = None
    ai_explanation_status: Literal["completed", "failed", "skipped"]

    model_name: str | None = None
