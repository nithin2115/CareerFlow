import re
from typing import Any
from datetime import datetime ,timezone

from app.schemas.resume_ats import (
    ATSParsingChecks,
    ATSSectionResult,
    ResumeATSAnalysisResponse,
    ResumeATSSections,
)

# Standard headings and common alternatives.
SECTION_HEADINGS = {
    "professional_summary": [
        "professional summary",
        "summary",
        "profile",
        "career objective",
        "objective",
        "about me",
    ],
    "skills": [
        "technical skills",
        "skills",
        "core skills",
        "key skills",
        "technical expertise",
        "competencies",
    ],
    "work_experience": [
        "work experience",
        "professional experience",
        "employment history",
        "experience",
        "work history",
    ],
    "education": [
        "education",
        "academic background",
        "educational qualifications",
        "academic qualifications",
    ],
    "projects": [
        "projects",
        "personal projects",
        "academic projects",
        "key projects",
        "project experience",
    ],
    "certifications": [
        "certifications",
        "certificates",
        "licenses and certifications",
        "professional certifications",
    ],
}


def normalize_heading(value: str) -> str:
    """Normalize a possible resume heading."""

    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()



def detect_section_heading(
    resume_text: str,
    section_name: str,
) -> tuple[str, str | None]:
    """
    Detect standard resume section headings.

    Supports exact headings and common heading extensions
    such as 'Technical Skills and Tools'.
    """

    aliases = SECTION_HEADINGS.get(section_name)

    if not aliases:
        raise ValueError(
            f"Unknown resume section: {section_name}"
        )

    lines = [
        normalize_heading(line)
        for line in resume_text.splitlines()
        if line.strip()
    ]

    matches = []

    for line in lines:
        for heading in aliases:
            normalized_heading = normalize_heading(heading)

            # Exact heading match.
            if line == normalized_heading:
                matches.append(heading)
                break

            # Allow common heading extensions.
            if line.startswith(normalized_heading + " "):
                extension = line[len(normalized_heading):].strip()

                allowed_extensions = {
                    "and tools",
                    "and technologies",
                    "and expertise",
                    "and qualifications",
                    "and achievements",
                    "and experience",
                }

                if extension in allowed_extensions:
                    matches.append(heading)
                    break

    # Remove duplicate aliases for the same detected heading.
    matches = list(dict.fromkeys(matches))

    if len(matches) == 1:
        return "recognized", matches[0]

    if len(matches) > 1:
        return "ambiguous", matches[0]

    return "not_recognized", None




def evaluate_section(
    resume_text: str,
    section_name: str,
    is_fresher: bool = False,
) -> ATSSectionResult:
    """Evaluate recognition of one standard section."""

    if section_name == "work_experience" and is_fresher:
        return ATSSectionResult(
            status="not_applicable",
            detected_heading=None,
            issues=[],
            recommendations=[],
        )

    status, detected_heading = detect_section_heading(
        resume_text,
        section_name,
    )

    issues = []
    recommendations = []

    if status == "not_recognized":
        issues.append(
            f"No standard {section_name.replace('_', ' ')} heading was detected."
        )
        recommendations.append(
            f"Consider adding a clearly labeled {section_name.replace('_', ' ')} heading."
        )

    elif status == "ambiguous":
        issues.append(
            f"Multiple possible {section_name.replace('_', ' ')} headings were detected."
        )
        recommendations.append(
            "Use one clear and consistent section heading."
        )

    return ATSSectionResult(
        status=status,
        detected_heading=detected_heading,
        issues=issues,
        recommendations=recommendations,
    )

def is_valid_email(email: Any) -> bool:
    """Check basic email format."""

    if not isinstance(email, str):
        return False

    return bool(
        re.fullmatch(
            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
            email.strip(),
        )
    )



def is_valid_email(email: Any) -> bool:
    """Validate a basic email address format."""

    if not isinstance(email, str):
        return False

    email = email.strip()

    if not email or len(email) > 254:
        return False

    pattern = (
        r"[A-Za-z0-9_%+-]+"
        r"(?:\.[A-Za-z0-9_%+-]+)*"
        r"@"
        r"[A-Za-z0-9-]+"
        r"(?:\.[A-Za-z0-9-]+)*"
        r"\.[A-Za-z]{2,}"
    )

    return bool(re.fullmatch(pattern, email))


def is_valid_phone(phone: Any) -> bool:
    """Validate a basic international phone number."""

    if not isinstance(phone, str):
        return False

    digits = re.sub(r"\D", "", phone)

    return 7 <= len(digits) <= 15


def evaluate_contact(
    resume_text: str,
    analysis_data: dict[str, Any],
) -> tuple[ATSSectionResult, int]:
    """
    Validate structured contact details against extracted PDF text.

    Contact parsing contributes 25 points:
    email = 12 points
    phone = 13 points
    """

    contact = analysis_data.get("contact") or {}

    email = contact.get("email")
    phone = contact.get("phone")

    issues = []
    recommendations = []
    score = 0

    # 1. Validate and match email.
    extracted_emails = re.findall(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        resume_text,
    )

    matching_email = (
        isinstance(email, str)
        and is_valid_email(email)
        and any(
            extracted_email.casefold() == email.strip().casefold()
            for extracted_email in extracted_emails
        )
    )

    if matching_email:
        score += 12
    else:
        issues.append(
            "A valid, matching email address was not detected."
        )
        recommendations.append(
            "Include a clearly written email address in the resume."
        )

    # 2. Validate and match phone.
    if is_valid_phone(phone):

        phone_digits = re.sub(r"\D", "", phone)

        phone_pattern = (
            r"(?<!\d)"
            r"\+?\d(?:[ \t().-]*\d){5,}"
            r"(?!\d)"
        )

        extracted_phones = re.findall(
            phone_pattern,
            resume_text,
        )

        matching_phone = any(
            re.sub(r"\D", "", extracted_phone) == phone_digits
            for extracted_phone in extracted_phones
        )

        if matching_phone:
            score += 13
        else:
            issues.append(
                "The extracted phone number could not be verified in the PDF text."
            )
            recommendations.append(
                "Use a clearly written phone number in the contact section."
            )

    else:
        issues.append(
            "A valid phone number was not detected."
        )
        recommendations.append(
            "Include a valid contact phone number."
        )

    # 3. Determine contact recognition status.
    if score == 25:
        status = "recognized"
    elif score > 0:
        status = "ambiguous"
    else:
        status = "not_recognized"

    return (
        ATSSectionResult(
            status=status,
            detected_heading=None,
            issues=issues,
            recommendations=recommendations,
        ),
        score,
    )


def evaluate_extraction(
    extraction_data: dict[str, Any],
) -> tuple[ATSParsingChecks, int]:
    """
    Evaluate PDF extraction quality.

    Maximum score: 40 points.
    """

    total_pages = extraction_data["total_pages"]
    pages_with_text = extraction_data["pages_with_text"]
    text_length = extraction_data["text_length"]

    extraction_issues = extraction_data.get(
        "extraction_issues",
        [],
    )

    score = 0
    issues = list(extraction_issues)

    if total_pages > 0:
        page_ratio = pages_with_text / total_pages
        score += round(page_ratio * 20)

    if text_length >= 1000:
        score += 10
    elif text_length >= 300:
        score += 7
    elif text_length >= 100:
        score += 4
    elif text_length > 0:
        score += 2
    else:
        issues.append("Insufficient readable text was extracted.")

    if not extraction_issues and pages_with_text == total_pages:
        score += 10
    else:
        issues.append(
            "Some pages may have incomplete or unavailable text extraction."
        )

    score = min(score, 40)

    checks = ATSParsingChecks(
        extraction_successful=text_length > 0,
        total_pages=total_pages,
        pages_with_text=pages_with_text,
        text_length=text_length,
        reading_order_issues=[],
        extraction_issues=issues,
    )

    return checks, score


def evaluate_resume_ats(
    resume_id: int,
    analysis_id: int,
    resume_text: str,
    extraction_data: dict[str, Any],
    analysis_data: dict[str, Any],
    is_fresher: bool = False,
) -> ResumeATSAnalysisResponse:
    """
    Evaluate general ATS readiness using deterministic rules.

    Score:
        Text extraction: 40
        Section recognition: 35
        Contact parsing: 25
        Total: 100

    For freshers, work experience is not applicable.
    The final score is normalized against applicable points.
    """

    if not resume_text or not resume_text.strip():
        raise ValueError("Resume text cannot be empty.")

    if not isinstance(analysis_data, dict):
        raise ValueError(
            "Resume analysis data must be a dictionary."
        )

    # 1. Evaluate PDF extraction.
    parsing_checks, extraction_score = evaluate_extraction(
        extraction_data
    )

    # 2. Evaluate standard section headings.
    section_results = {}

    section_weights = {
        "professional_summary": 5,
        "skills": 6,
        "work_experience": 6,
        "education": 6,
        "projects": 6,
        "certifications": 6,
    }

    section_score = 0
    applicable_section_weight = 0
    recommendations = []

    for section_name, weight in section_weights.items():

        result = evaluate_section(
            resume_text=resume_text,
            section_name=section_name,
            is_fresher=is_fresher,
        )

        section_results[section_name] = result

        # Exclude non-applicable sections from the denominator.
        if result.status != "not_applicable":
            applicable_section_weight += weight

            if result.status == "recognized":
                section_score += weight

        recommendations.extend(result.recommendations)

    # 3. Evaluate contact information.
    contact_result, contact_score = evaluate_contact(
        resume_text,
        analysis_data,
    )

    section_results["contact"] = contact_result

    recommendations.extend(contact_result.recommendations)
    recommendations.extend(parsing_checks.extraction_issues)

    # 4. Calculate applicable maximum score.
    applicable_total = (
        40
        + applicable_section_weight
        + 25
    )

    earned_total = (
        extraction_score
        + section_score
        + contact_score
    )

    # 5. Normalize the final ATS score to 100.
    ats_score = round(
        (earned_total / applicable_total) * 100
    ) if applicable_total else 0

    ats_score = max(0, min(100, ats_score))

    return ResumeATSAnalysisResponse(
        resume_id=resume_id,
        analysis_id=analysis_id,
        ats_score=ats_score,
        sections=ResumeATSSections(**section_results),
        parsing_checks=parsing_checks,
        recommendations=list(dict.fromkeys(recommendations)),
        ai_feedback=None,
        ai_feedback_status="pending",
        evaluated_at=datetime.now(timezone.utc),
    )
