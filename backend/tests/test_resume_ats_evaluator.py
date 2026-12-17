
import pytest

from app.services.ai.resume_ats_evaluator import (
    normalize_heading,
    detect_section_heading,
    evaluate_section,
    is_valid_email,
    is_valid_phone,
    evaluate_contact,
    evaluate_extraction,
    evaluate_resume_ats,
)


# --------------------------------------------------
# Shared test data
# --------------------------------------------------

VALID_RESUME_TEXT = """
Test Candidate
candidate@example.com
+91-9876543210

Professional Summary
Python developer with backend experience.

Technical Skills
Python, SQL, FastAPI.

Work Experience
Software Developer.

Education
B.Tech Computer Science.

Projects
CareerFlow.

Certifications
Python Certification.
"""

VALID_EXTRACTION_DATA = {
    "total_pages": 2,
    "pages_with_text": 2,
    "text_length": 1200,
    "extraction_issues": [],
}

VALID_ANALYSIS_DATA = {
    "contact": {
        "name": "Test Candidate",
        "email": "candidate@example.com",
        "phone": "+91-9876543210",
    }
}


# --------------------------------------------------
# 1. Heading normalization
# --------------------------------------------------

def test_normalize_heading():
    assert normalize_heading("  Technical Skills:  ") == "technical skills"


# --------------------------------------------------
# 2. Section heading detection
# --------------------------------------------------

@pytest.mark.parametrize(
    "text, section, expected_heading",
    [
        ("Professional Summary", "professional_summary", "professional summary"),
        ("SUMMARY", "professional_summary", "summary"),
        ("Career Objective", "professional_summary", "career objective"),
        ("Technical Skills", "skills", "technical skills"),
        ("Technical Skills and Tools", "skills", "technical skills"),
        ("Work Experience", "work_experience", "work experience"),
        ("Academic Background", "education", "academic background"),
        ("Personal Projects", "projects", "personal projects"),
        ("Certifications", "certifications", "certifications"),
    ],
)
def test_detect_section_heading_recognized(
    text,
    section,
    expected_heading,
):
    status, detected_heading = detect_section_heading(text, section)

    assert status == "recognized"
    assert detected_heading == expected_heading


def test_detect_section_heading_not_recognized():
    status, heading = detect_section_heading(
        "I have experience in Python and SQL.",
        "skills",
    )

    assert status == "not_recognized"
    assert heading is None


def test_detect_section_heading_ambiguous():
    text = """
    Skills
    Technical Skills
    """

    status, heading = detect_section_heading(text, "skills")

    assert status == "ambiguous"
    assert heading is not None


def test_detect_section_heading_unknown_section():
    with pytest.raises(ValueError, match="Unknown resume section"):
        detect_section_heading("Education", "unknown_section")


# --------------------------------------------------
# 3. Section evaluation
# --------------------------------------------------

def test_evaluate_section_recognized():
    result = evaluate_section(
        VALID_RESUME_TEXT,
        "skills",
    )

    assert result.status == "recognized"
    assert result.detected_heading == "technical skills"
    assert result.issues == []


def test_evaluate_section_missing_heading():
    result = evaluate_section(
        "Python developer with SQL knowledge.",
        "skills",
    )

    assert result.status == "not_recognized"
    assert len(result.issues) > 0
    assert len(result.recommendations) > 0


def test_evaluate_section_fresher_work_experience():
    result = evaluate_section(
        VALID_RESUME_TEXT,
        "work_experience",
        is_fresher=True,
    )

    assert result.status == "not_applicable"
    assert result.issues == []
    assert result.recommendations == []


# --------------------------------------------------
# 4. Email and phone validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "email",
    [
        "candidate@example.com",
        "first.last@example.co.in",
        "user123@gmail.com",
    ],
)
def test_valid_email(email):
    assert is_valid_email(email) is True


@pytest.mark.parametrize(
    "email",
    [
        "",
        "invalid-email",
        "user@",
        "user@example",
        "user..name@example.com",
        None,
        123,
    ],
)
def test_invalid_email(email):
    assert is_valid_email(email) is False


@pytest.mark.parametrize(
    "phone",
    [
        "+91-9876543210",
        "9876543210",
        "+1 202 555 0123",
    ],
)
def test_valid_phone(phone):
    assert is_valid_phone(phone) is True


@pytest.mark.parametrize(
    "phone",
    [
        "",
        "123",
        "1234567890123456",
        None,
        9876543210,
    ],
)
def test_invalid_phone(phone):
    assert is_valid_phone(phone) is False


# --------------------------------------------------
# 5. Contact evaluation
# --------------------------------------------------

def test_evaluate_contact_all_details_match():
    result, score = evaluate_contact(
        VALID_RESUME_TEXT,
        VALID_ANALYSIS_DATA,
    )

    assert score == 25
    assert result.status == "recognized"
    assert result.issues == []


def test_evaluate_contact_email_only_matches():
    analysis_data = {
        "contact": {
            "email": "candidate@example.com",
            "phone": "+919999999999",
        }
    }

    result, score = evaluate_contact(
        VALID_RESUME_TEXT,
        analysis_data,
    )

    assert score == 12
    assert result.status == "ambiguous"


def test_evaluate_contact_no_details_match():
    analysis_data = {
        "contact": {
            "email": "wrong@example.com",
            "phone": "+919999999999",
        }
    }

    result, score = evaluate_contact(
        VALID_RESUME_TEXT,
        analysis_data,
    )

    assert score == 0
    assert result.status == "not_recognized"
    assert len(result.issues) == 2


# --------------------------------------------------
# 6. PDF extraction evaluation
# --------------------------------------------------

def test_evaluate_extraction_perfect():
    checks, score = evaluate_extraction(VALID_EXTRACTION_DATA)

    assert score == 40
    assert checks.extraction_successful is True
    assert checks.total_pages == 2
    assert checks.pages_with_text == 2
    assert checks.extraction_issues == []


def test_evaluate_extraction_partial_pages():
    extraction_data = {
        "total_pages": 2,
        "pages_with_text": 1,
        "text_length": 200,
        "extraction_issues": [],
    }

    checks, score = evaluate_extraction(extraction_data)

    assert score == 14
    assert checks.extraction_successful is True
    assert len(checks.extraction_issues) > 0


def test_evaluate_extraction_with_no_readable_text():
    extraction_data = {
        "total_pages": 1,
        "pages_with_text": 0,
        "text_length": 0,
        "extraction_issues": [
            "No readable text found on page 1."
        ],
    }

    checks, score = evaluate_extraction(extraction_data)

    assert score == 0
    assert checks.extraction_successful is False
    assert len(checks.extraction_issues) >= 2


# --------------------------------------------------
# 7. Complete ATS evaluation
# --------------------------------------------------

def test_evaluate_resume_ats_experienced_candidate():
    result = evaluate_resume_ats(
        resume_id=1,
        analysis_id=10,
        resume_text=VALID_RESUME_TEXT,
        extraction_data=VALID_EXTRACTION_DATA,
        analysis_data=VALID_ANALYSIS_DATA,
        is_fresher=False,
    )

    assert result.resume_id == 1
    assert result.analysis_id == 10
    assert result.ats_score == 100
    assert result.sections.work_experience.status == "recognized"
    assert result.sections.contact.status == "recognized"
    assert result.ai_feedback_status == "pending"


def test_evaluate_resume_ats_fresher_candidate():
    result = evaluate_resume_ats(
        resume_id=2,
        analysis_id=20,
        resume_text=VALID_RESUME_TEXT,
        extraction_data=VALID_EXTRACTION_DATA,
        analysis_data=VALID_ANALYSIS_DATA,
        is_fresher=True,
    )

    assert result.ats_score == 100
    assert result.sections.work_experience.status == "not_applicable"


def test_evaluate_resume_ats_invalid_contact():
    analysis_data = {
        "contact": {
            "email": "wrong@example.com",
            "phone": "123",
        }
    }

    result = evaluate_resume_ats(
        resume_id=3,
        analysis_id=30,
        resume_text=VALID_RESUME_TEXT,
        extraction_data=VALID_EXTRACTION_DATA,
        analysis_data=analysis_data,
    )

    assert result.ats_score == 75
    assert result.sections.contact.status == "not_recognized"


def test_evaluate_resume_ats_empty_text():
    with pytest.raises(ValueError, match="Resume text cannot be empty"):
        evaluate_resume_ats(
            resume_id=1,
            analysis_id=10,
            resume_text="",
            extraction_data=VALID_EXTRACTION_DATA,
            analysis_data=VALID_ANALYSIS_DATA,
        )


def test_evaluate_resume_ats_invalid_analysis_data():
    with pytest.raises(ValueError, match="must be a dictionary"):
        evaluate_resume_ats(
            resume_id=1,
            analysis_id=10,
            resume_text=VALID_RESUME_TEXT,
            extraction_data=VALID_EXTRACTION_DATA,
            analysis_data=[],
        )
