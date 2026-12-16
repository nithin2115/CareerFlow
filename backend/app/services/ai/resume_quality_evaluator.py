
from datetime import datetime, timezone
from typing import Any

from app.schemas.resume_quality import (
    ResumeQualityCheckResponse,
    ResumeQualitySections,
    ResumeSectionQuality,
)


# Weight assigned to each resume section.
SECTION_WEIGHTS = {
    "contact": 10,
    "professional_summary": 10,
    "skills": 15,
    "work_experience": 20,
    "education": 15,
    "projects": 20,
    "certifications": 10,
}


# Score multiplier for each evaluation status.
STATUS_SCORES = {
    "complete": 1.0,
    "needs_improvement": 0.7,
    "incomplete": 0.4,
    "missing": 0.0,
}


def _convert_analysis_to_dict(analysis_data: Any) -> dict:
    """
    Convert Pydantic resume analysis or dictionary
    into a standard Python dictionary.
    """
    if hasattr(analysis_data, "model_dump"):
        return analysis_data.model_dump()

    if isinstance(analysis_data, dict):
        return analysis_data

    raise ValueError("Invalid resume analysis data.")


def _evaluate_contact(contact: dict) -> ResumeSectionQuality:
    issues = []
    recommendations = []

    if not contact.get("name"):
        issues.append("Candidate name is missing.")
        recommendations.append("Add your full name.")

    if not contact.get("email"):
        issues.append("Email address is missing.")
        recommendations.append("Add a professional email address.")

    if not contact.get("phone"):
        issues.append("Phone number is missing.")
        recommendations.append("Add a contact number.")

    if not contact.get("location"):
        recommendations.append(
            "Consider adding your city or location."
        )

    if len(issues) == 0:
        status = "complete"
    elif len(issues) == 3:
        status = "missing"
    else:
        status = "incomplete"

    return ResumeSectionQuality(
        status=status,
        issues=issues,
        recommendations=recommendations,
    )


def _evaluate_summary(
    summary: str | None,
) -> ResumeSectionQuality:

    if not summary or not summary.strip():
        return ResumeSectionQuality(
            status="missing",
            issues=["Professional summary is missing."],
            recommendations=[
                "Add a professional summary describing your "
                "background, skills, and career objectives."
            ],
        )

    if len(summary.strip()) < 80:
        return ResumeSectionQuality(
            status="needs_improvement",
            issues=["Professional summary is too short."],
            recommendations=[
                "Expand your summary with relevant skills, "
                "experience, and career goals."
            ],
        )

    return ResumeSectionQuality(status="complete")


def _evaluate_skills(skills: list) -> ResumeSectionQuality:

    if not skills:
        return ResumeSectionQuality(
            status="missing",
            issues=["No skills were identified."],
            recommendations=[
                "Add relevant technical and professional skills."
            ],
        )

    if len(skills) < 3:
        return ResumeSectionQuality(
            status="incomplete",
            issues=["Very few skills were identified."],
            recommendations=[
                "Add more relevant skills supported by "
                "your education, projects, or experience."
            ],
        )

    return ResumeSectionQuality(status="complete")


def _evaluate_work_experience(
    experiences: list,
    is_fresher: bool,
) -> ResumeSectionQuality:

    if not experiences:
        if is_fresher:
            return ResumeSectionQuality(
                status="not_applicable",
                recommendations=[
                    "As a fresher, highlight academic projects, "
                    "internships, and practical experience."
                ],
            )

        return ResumeSectionQuality(
            status="missing",
            issues=["No work experience was identified."],
            recommendations=[
                "Add relevant professional experience or "
                "internships where applicable."
            ],
        )

    issues = []

    for experience in experiences:

        if not experience.get("company"):
            issues.append(
                "An experience entry is missing its company name."
            )

        if not experience.get("job_title"):
            issues.append(
                "An experience entry is missing its job title."
            )

        if not experience.get("responsibilities"):
            issues.append(
                "An experience entry has no responsibilities."
            )

    if issues:
        return ResumeSectionQuality(
            status="needs_improvement",
            issues=issues,
            recommendations=[
                "Add company names, job titles, and clear "
                "responsibilities to your experience entries."
            ],
        )

    return ResumeSectionQuality(status="complete")


def _evaluate_education(education: list) -> ResumeSectionQuality:

    if not education:
        return ResumeSectionQuality(
            status="missing",
            issues=["Education details are missing."],
            recommendations=[
                "Add your degree, institution, and field of study."
            ],
        )

    issues = []

    for item in education:

        if not item.get("institution"):
            issues.append(
                "An education entry is missing its institution name."
            )

        if not item.get("degree"):
            issues.append(
                "An education entry is missing its degree."
            )

    if issues:
        return ResumeSectionQuality(
            status="incomplete",
            issues=issues,
            recommendations=[
                "Complete your education details with "
                "institution names and degree information."
            ],
        )

    return ResumeSectionQuality(status="complete")


def _evaluate_projects(projects: list) -> ResumeSectionQuality:

    if not projects:
        return ResumeSectionQuality(
            status="missing",
            issues=["No projects were identified."],
            recommendations=[
                "Add relevant academic, personal, or professional projects."
            ],
        )

    issues = []

    for project in projects:

        if not project.get("name"):
            issues.append("A project is missing its name.")

        if not project.get("description"):
            issues.append("A project is missing its description.")

        if not project.get("technologies"):
            issues.append(
                "A project has no technologies listed."
            )

    if issues:
        return ResumeSectionQuality(
            status="needs_improvement",
            issues=issues,
            recommendations=[
                "Add project names, descriptions, and technologies. "
                "Explain the purpose and implementation of each project."
            ],
        )

    return ResumeSectionQuality(status="complete")


def _evaluate_certifications(
    certifications: list,
) -> ResumeSectionQuality:

    # Certifications are optional for every candidate.
    if not certifications:
        return ResumeSectionQuality(
            status="not_applicable",
        )

    issues = []

    for certification in certifications:

        if not certification.get("name"):
            issues.append(
                "A certification entry is missing its name."
            )

    if issues:
        return ResumeSectionQuality(
            status="incomplete",
            issues=issues,
            recommendations=[
                "Provide the certification name for each entry."
            ],
        )

    return ResumeSectionQuality(
        status="complete"
    )


def _calculate_completeness_score(
    sections: ResumeQualitySections,
) -> int:
    """
    Calculate a weighted completeness score.

    Sections marked not_applicable are excluded
    from the total possible weight.
    """

    earned_weight = 0.0
    applicable_weight = 0

    for section_name, weight in SECTION_WEIGHTS.items():

        section = getattr(sections, section_name)

        if section.status == "not_applicable":
            continue

        applicable_weight += weight

        multiplier = STATUS_SCORES[section.status]

        earned_weight += weight * multiplier

    if applicable_weight == 0:
        return 0

    score = (earned_weight / applicable_weight) * 100

    return round(score)


def evaluate_resume_quality(
    *,
    resume_id: int,
    analysis_id: int,
    analysis_data: Any,
    is_fresher: bool = False,
) -> ResumeQualityCheckResponse:
    """
    Evaluate resume completeness using Python rules.

    AI recommendations will be integrated separately.
    """

    if resume_id <= 0 or analysis_id <= 0:
        raise ValueError(
            "Resume ID and analysis ID must be positive."
        )

    data = _convert_analysis_to_dict(analysis_data)

    sections = ResumeQualitySections(
        contact=_evaluate_contact(
            data.get("contact") or {}
        ),

        professional_summary=_evaluate_summary(
            data.get("professional_summary")
        ),

        skills=_evaluate_skills(
            data.get("skills") or []
        ),

        work_experience=_evaluate_work_experience(
            data.get("work_experience") or [],
            is_fresher,
        ),

        education=_evaluate_education(
            data.get("education") or []
        ),

        projects=_evaluate_projects(
            data.get("projects") or []
        ),

        certifications=_evaluate_certifications(
            data.get("certifications") or []
        ),
    )

    completeness_score = _calculate_completeness_score(
        sections
    )

    recommendations = []

    for section_name in SECTION_WEIGHTS:

        section = getattr(sections, section_name)

        if section.status == "not_applicable":
            continue

        recommendations.extend(section.recommendations)

    # Remove duplicate recommendations while preserving order.
    recommendations = list(dict.fromkeys(recommendations))

    return ResumeQualityCheckResponse(
        resume_id=resume_id,
        analysis_id=analysis_id,
        completeness_score=completeness_score,
        sections=sections,
        recommendations=recommendations,
        evaluated_at=datetime.now(timezone.utc),
    )
