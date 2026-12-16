from pydantic import BaseModel, ConfigDict, Field
from typing import Any
from datetime import datetime
class ContactInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None


class SkillItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    category: str | None = None
    evidence: str | None = None


class WorkExperience(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company: str | None = None
    job_title: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    responsibilities: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)


class Education(BaseModel):
    model_config = ConfigDict(extra="forbid")

    institution: str | None = None
    degree: str | None = None
    field_of_study: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    grade: str | None = None


class Project(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    technologies: list[str] = Field(default_factory=list)


class Certification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    issuer: str | None = None
    issue_date: str | None = None


class ResumeAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contact: ContactInfo = Field(default_factory=ContactInfo)

    professional_summary: str | None = None

    skills: list[SkillItem] = Field(default_factory=list)

    work_experience: list[WorkExperience] = Field(
        default_factory=list
    )

    education: list[Education] = Field(
        default_factory=list
    )

    projects: list[Project] = Field(
        default_factory=list
    )

    certifications: list[Certification] = Field(
        default_factory=list
    )

class ResumeAnalysisHistoryItem(BaseModel):
    """Metadata for one resume analysis version."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    resume_id: int
    analysis_version: int
    model_name: str
    created_at: datetime

class ResumeAnalysisHistoryResponse(BaseModel):
    """Paginated response containing resume analysis history."""

    items: list[ResumeAnalysisHistoryItem]

    total: int
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total_pages: int


class ResumeAnalysisDetailResponse(ResumeAnalysisHistoryItem):
    """Complete details of a particular resume analysis."""

    analysis_data: dict[str, Any]
