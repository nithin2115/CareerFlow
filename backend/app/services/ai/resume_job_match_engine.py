
import re
from datetime import date, datetime
from typing import Any

from app.schemas.resume_job_match import (
    EducationMatch,
    ExperienceMatch,
    MatchScoreBreakdown,
    ResumeJobMatchResult,
    SkillMatchItem,
)


# Scoring weights. Applicable categories are dynamically normalized
# when a job does not specify every requirement category.
SCORING_WEIGHTS = {
    "required_skills": 0.60,
    "preferred_skills": 0.15,
    "experience": 0.15,
    "education": 0.10,
}


def normalize_text(value: str | None) -> str:
    """Normalize text for conservative, case-insensitive comparisons."""
    if not value:
        return ""

    value = value.casefold().strip()
    value = re.sub(r"[^a-z0-9+#.]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def get_resume_skills(analysis_data: dict[str, Any]) -> set[str]:
    """Extract normalized skills from saved resume analysis."""
    skills = set()

    for skill in analysis_data.get("skills", []):
        if isinstance(skill, dict):
            name = normalize_text(skill.get("name"))
            if name:
                skills.add(name)

    return skills


def calculate_skill_matches(
    resume_skills: set[str],
    job_skills: list[dict[str, Any]],
    importance: str,
) -> tuple[list[SkillMatchItem], list[SkillMatchItem], float | None]:
    """
    Compare resume skills with job skills.

    Returns:
        matched skills,
        missing skills,
        coverage score (None if no job skills exist).
    """
    matched = []
    missing = []

    for requirement in job_skills:
        if not isinstance(requirement, dict):
            continue

        name = requirement.get("name", "")
        normalized_name = normalize_text(name)

        if not normalized_name:
            continue

        is_matched = normalized_name in resume_skills

        item = SkillMatchItem(
            name=name,
            matched=is_matched,
            category=requirement.get("category"),
            importance=importance,
            reason=requirement.get("reason"),
        )

        if is_matched:
            matched.append(item)
        else:
            missing.append(item)

    total = len(matched) + len(missing)

    if total == 0:
        return matched, missing, None

    score = (len(matched) / total) * 100

    return matched, missing, score


def parse_resume_date(value: str | None) -> date | None:
    """Parse common resume date formats without guessing unknown dates."""
    if not value:
        return None

    value = value.strip()

    if not value:
        return None

    normalized = value.casefold()

    if normalized in {
        "present",
        "current",
        "currently",
        "till date",
        "to date",
    }:
        return date.today()

    formats = [
        "%Y-%m-%d",
        "%Y-%m",
        "%Y",
        "%b %Y",
        "%B %Y",
        "%m/%Y",
        "%m-%Y",
        "%d/%m/%Y",
        "%d-%m-%Y",
    ]

    for fmt in formats:
        try:
            parsed = datetime.strptime(value, fmt).date()

            # A year-only date represents January of that year.
            if fmt == "%Y":
                return date(parsed.year, 1, 1)

            return parsed
        except ValueError:
            continue

    return None


def calculate_candidate_experience(
    analysis_data: dict[str, Any],
) -> float | None:
    """
    Calculate experience from parseable work-history date ranges.

    Overlapping employment periods are merged to avoid double counting.
    Returns None if no valid date range is available.
    """
    intervals: list[tuple[date, date]] = []

    for experience in analysis_data.get("work_experience", []):
        if not isinstance(experience, dict):
            continue

        start = parse_resume_date(experience.get("start_date"))
        end = parse_resume_date(experience.get("end_date"))

        if start is None or end is None:
            continue

        if end < start:
            continue

        intervals.append((start, end))

    if not intervals:
        return None

    intervals.sort(key=lambda item: item[0])

    merged = []
    current_start, current_end = intervals[0]

    for start, end in intervals[1:]:
        if start <= current_end:
            current_end = max(current_end, end)
        else:
            merged.append((current_start, current_end))
            current_start, current_end = start, end

    merged.append((current_start, current_end))

    total_days = sum(
        (end - start).days
        for start, end in merged
    )

    return round(total_days / 365.25, 2)


def compare_experience(
    analysis_data: dict[str, Any],
    experience_requirement: dict[str, Any],
) -> tuple[ExperienceMatch, float | None]:
    """Compare calculated resume experience against job requirements."""
    minimum = experience_requirement.get("minimum_years")
    maximum = experience_requirement.get("maximum_years")

    if minimum is None and maximum is None:
        return ExperienceMatch(), None

    candidate_years = calculate_candidate_experience(analysis_data)

    if candidate_years is None:
        return (
            ExperienceMatch(
                required_min_years=minimum,
                required_max_years=maximum,
                status="not_assessed",
                explanation=(
                    "Work experience dates could not be reliably "
                    "calculated from the resume."
                ),
            ),
            None,
        )

    if minimum is not None and candidate_years < minimum:
        status = "below_requirement"
        score = (
            min(candidate_years / minimum, 1.0) * 100
            if minimum > 0
            else 100.0
        )
        explanation = (
            f"Calculated experience is {candidate_years} years; "
            f"the minimum required is {minimum} years."
        )

    elif maximum is not None and candidate_years > maximum:
        status = "meets_requirement"
        score = 100.0
        explanation = (
            f"Calculated experience is {candidate_years} years, "
            f"which exceeds the preferred maximum of {maximum} years."
        )

    else:
        status = "meets_requirement"
        score = 100.0
        explanation = (
            f"Calculated experience is {candidate_years} years "
            "and meets the stated requirement."
        )

    return (
        ExperienceMatch(
            required_min_years=minimum,
            required_max_years=maximum,
            candidate_years=candidate_years,
            status=status,
            explanation=explanation,
        ),
        score,
    )


def compare_education(
    analysis_data: dict[str, Any],
    education_requirements: list[dict[str, Any]],
) -> tuple[EducationMatch, float | None]:
    """Compare candidate education with the job's education criteria."""
    if not education_requirements:
        return EducationMatch(), None

    # Prioritize explicitly required education criteria.
    requirements = sorted(
        education_requirements,
        key=lambda item: (
            item.get("importance") != "required"
        ),
    )

    requirement = requirements[0]

    required_qualification = requirement.get("qualification")
    required_field = requirement.get("field_of_study")

    education_records = analysis_data.get("education", [])

    if not education_records:
        return (
            EducationMatch(
                required_qualification=required_qualification,
                required_field_of_study=required_field,
                status="not_assessed",
                explanation="No education information was found in the resume.",
            ),
            None,
        )

    # Use the latest education record when dates are available.
    candidate = education_records[-1]

    candidate_degree = candidate.get("degree")
    candidate_field = candidate.get("field_of_study")

    qualification_status = None
    field_status = None

    if required_qualification:
        required = normalize_text(required_qualification)
        actual = normalize_text(candidate_degree)

        if not actual:
            qualification_status = None
        elif actual == required or required in actual or actual in required:
            qualification_status = True
        else:
            qualification_status = False

    if required_field:
        required = normalize_text(required_field)
        actual = normalize_text(candidate_field)

        if not actual:
            field_status = None
        elif actual == required or required in actual or actual in required:
            field_status = True
        else:
            field_status = False

    checks = [
        value
        for value in (qualification_status, field_status)
        if value is not None
    ]

    if not checks:
        return (
            EducationMatch(
                candidate_qualification=candidate_degree,
                required_qualification=required_qualification,
                candidate_field_of_study=candidate_field,
                required_field_of_study=required_field,
                status="not_assessed",
                explanation="Available education information is insufficient.",
            ),
            None,
        )

    matched_count = sum(checks)
    score = (matched_count / len(checks)) * 100

    if matched_count == len(checks):
        status = "meets_requirement"
    elif matched_count == 0:
        status = "does_not_meet"
    else:
        status = "partially_meets"

    return (
        EducationMatch(
            candidate_qualification=candidate_degree,
            required_qualification=required_qualification,
            candidate_field_of_study=candidate_field,
            required_field_of_study=required_field,
            status=status,
            explanation=(
                "Education comparison is based on the available "
                "qualification and field-of-study information."
            ),
        ),
        score,
    )


def calculate_overall_score(
    category_scores: dict[str, float | None],
) -> float:
    """Calculate a weighted score using only assessed categories."""
    applicable = {
        name: score
        for name, score in category_scores.items()
        if score is not None
    }

    if not applicable:
        return 0.0

    total_weight = sum(
        SCORING_WEIGHTS[name]
        for name in applicable
    )

    if total_weight == 0:
        return 0.0

    weighted_score = sum(
        score * SCORING_WEIGHTS[name]
        for name, score in applicable.items()
    )

    return round(weighted_score / total_weight, 2)


def generate_strengths(
    required_score: float | None,
    preferred_score: float | None,
    experience_match: ExperienceMatch,
    education_match: EducationMatch,
) -> list[str]:
    strengths = []

    if required_score is not None and required_score >= 70:
        strengths.append("Good coverage of required job skills.")

    if preferred_score is not None and preferred_score >= 70:
        strengths.append("Good coverage of preferred job skills.")

    if experience_match.status == "meets_requirement":
        strengths.append("Resume experience meets the stated requirement.")

    if education_match.status == "meets_requirement":
        strengths.append("Resume education matches the stated criteria.")

    return strengths


def generate_improvement_areas(
    missing_required: list[SkillMatchItem],
    missing_preferred: list[SkillMatchItem],
    experience_match: ExperienceMatch,
    education_match: EducationMatch,
) -> list[str]:
    areas = []

    if missing_required:
        names = ", ".join(item.name for item in missing_required)
        areas.append(f"Required skills not evidenced in resume: {names}.")

    if missing_preferred:
        names = ", ".join(item.name for item in missing_preferred)
        areas.append(f"Preferred skills not evidenced in resume: {names}.")

    if experience_match.status == "below_requirement":
        areas.append("Resume experience is below the stated minimum.")

    if education_match.status in {
        "partially_meets",
        "does_not_meet",
    }:
        areas.append("Review the education criteria for this job.")

    return areas


def calculate_resume_job_match(
    analysis_data: dict[str, Any],
    requirement_data: dict[str, Any],
) -> ResumeJobMatchResult:
    """
    Generate a deterministic resume-to-job match result.

    Inputs must be previously saved ResumeAnalysis.analysis_data
    and JobRequirementAnalysis.requirement_data.
    """
    resume_skills = get_resume_skills(analysis_data)

    required_skills = requirement_data.get("required_skills", [])
    preferred_skills = requirement_data.get("preferred_skills", [])

    matching_required, missing_required, required_score = (
        calculate_skill_matches(
            resume_skills,
            required_skills,
            "must_have",
        )
    )

    matching_preferred, missing_preferred, preferred_score = (
        calculate_skill_matches(
            resume_skills,
            preferred_skills,
            "good_to_have",
        )
    )

    experience_match, experience_score = compare_experience(
        analysis_data,
        requirement_data.get("experience", {}),
    )

    education_match, education_score = compare_education(
        analysis_data,
        requirement_data.get("education_requirements", []),
    )

    category_scores = {
        "required_skills": required_score,
        "preferred_skills": preferred_score,
        "experience": experience_score,
        "education": education_score,
    }

    overall_score = calculate_overall_score(category_scores)

    strengths = generate_strengths(
        required_score,
        preferred_score,
        experience_match,
        education_match,
    )

    improvement_areas = generate_improvement_areas(
        missing_required,
        missing_preferred,
        experience_match,
        education_match,
    )

    return ResumeJobMatchResult(
        overall_match_score=overall_score,
        score_breakdown=MatchScoreBreakdown(
            required_skills_score=round(required_score or 0.0, 2),
            preferred_skills_score=round(preferred_score or 0.0, 2),
            experience_score=round(experience_score or 0.0, 2),
            education_score=round(education_score or 0.0, 2),
        ),
        matching_required_skills=matching_required,
        missing_required_skills=missing_required,
        matching_preferred_skills=matching_preferred,
        missing_preferred_skills=missing_preferred,
        experience_match=experience_match,
        education_match=education_match,
        strengths=strengths,
        improvement_areas=improvement_areas,
    )
