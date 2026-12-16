
import pytest

from app.services.ai.resume_quality_evaluator import (
    evaluate_resume_quality,
)


def get_sample_analysis(certifications=None, work_experience=None):
    return {
        "contact": {
            "name": "Test Candidate",
            "email": "test@example.com",
            "phone": "9876543210",
            "location": "India",
        },
        "professional_summary": (
            "Python developer with knowledge of SQL, FastAPI, "
            "Django, PostgreSQL and REST API development."
        ),
        "skills": [
            {"name": "Python"},
            {"name": "SQL"},
            {"name": "FastAPI"},
        ],
        "work_experience": work_experience or [],
        "education": [
            {
                "institution": "ABC University",
                "degree": "B.Tech",
            }
        ],
        "projects": [
            {
                "name": "CareerFlow",
                "description": "AI-powered career platform.",
                "technologies": ["Python", "FastAPI", "PostgreSQL"],
            }
        ],
        "certifications": certifications or [],
    }


def test_fresher_without_experience_or_certifications():

    result = evaluate_resume_quality(
        resume_id=1,
        analysis_id=1,
        analysis_data=get_sample_analysis(),
        is_fresher=True,
    )

    assert result.sections.work_experience.status == "not_applicable"
    assert result.sections.certifications.status == "not_applicable"
    assert result.completeness_score == 100


def test_fresher_with_certifications():

    result = evaluate_resume_quality(
        resume_id=1,
        analysis_id=1,
        analysis_data=get_sample_analysis(
            certifications=[
                {
                    "name": "Python Certification",
                    "issuer": "ABC Institute",
                }
            ]
        ),
        is_fresher=True,
    )

    assert result.sections.work_experience.status == "not_applicable"
    assert result.sections.certifications.status == "complete"
    assert result.completeness_score == 100


def test_experienced_candidate_without_work_experience():

    result = evaluate_resume_quality(
        resume_id=1,
        analysis_id=1,
        analysis_data=get_sample_analysis(),
        is_fresher=False,
    )

    assert result.sections.work_experience.status == "missing"
    assert result.sections.certifications.status == "not_applicable"
    assert result.completeness_score == 78


def test_invalid_resume_id():

    with pytest.raises(ValueError):
        evaluate_resume_quality(
            resume_id=0,
            analysis_id=1,
            analysis_data=get_sample_analysis(),
            is_fresher=True,
        )

def test_invalid_analysis_id():
    with pytest.raises(ValueError):
        evaluate_resume_quality(
            resume_id=1,
            analysis_id=0,
            analysis_data=get_sample_analysis(),
            is_fresher=True,
        )


def test_missing_contact_details():
    analysis = get_sample_analysis()
    analysis["contact"] = {
        "name": "",
        "email": "",
        "phone": "",
    }

    result = evaluate_resume_quality(
        resume_id=1,
        analysis_id=1,
        analysis_data=analysis,
        is_fresher=True,
    )

    assert result.sections.contact.status == "missing"
    assert len(result.sections.contact.issues) == 3
    assert len(result.sections.contact.recommendations) >= 3


def test_short_professional_summary():
    analysis = get_sample_analysis()
    analysis["professional_summary"] = "Python developer."

    result = evaluate_resume_quality(
        resume_id=1,
        analysis_id=1,
        analysis_data=analysis,
        is_fresher=True,
    )

    assert result.sections.professional_summary.status == "needs_improvement"
    assert result.sections.professional_summary.issues


def test_missing_skills():
    analysis = get_sample_analysis()
    analysis["skills"] = []

    result = evaluate_resume_quality(
        resume_id=1,
        analysis_id=1,
        analysis_data=analysis,
        is_fresher=True,
    )

    assert result.sections.skills.status == "missing"
    assert result.sections.skills.issues
    assert result.sections.skills.recommendations


def test_incomplete_education():
    analysis = get_sample_analysis()
    analysis["education"] = [
        {
            "institution": "",
            "degree": "B.Tech",
        }
    ]

    result = evaluate_resume_quality(
        resume_id=1,
        analysis_id=1,
        analysis_data=analysis,
        is_fresher=True,
    )

    assert result.sections.education.status == "incomplete"
    assert result.sections.education.issues


def test_incomplete_project():
    analysis = get_sample_analysis()
    analysis["projects"] = [
        {
            "name": "CareerFlow",
            "description": "",
            "technologies": [],
        }
    ]

    result = evaluate_resume_quality(
        resume_id=1,
        analysis_id=1,
        analysis_data=analysis,
        is_fresher=True,
    )

    assert result.sections.projects.status == "needs_improvement"
    assert len(result.sections.projects.issues) == 2


def test_incomplete_certification():
    analysis = get_sample_analysis(
        certifications=[
            {
                "name": "",
                "issuer": "ABC Institute",
            }
        ]
    )

    result = evaluate_resume_quality(
        resume_id=1,
        analysis_id=1,
        analysis_data=analysis,
        is_fresher=True,
    )

    assert result.sections.certifications.status == "incomplete"
    assert result.sections.certifications.issues
    assert result.sections.certifications.recommendations


def test_incomplete_work_experience():
    analysis = get_sample_analysis(
        work_experience=[
            {
                "company": "",
                "job_title": "Python Developer",
                "responsibilities": [],
            }
        ]
    )

    result = evaluate_resume_quality(
        resume_id=1,
        analysis_id=1,
        analysis_data=analysis,
        is_fresher=False,
    )

    assert result.sections.work_experience.status == "needs_improvement"
    assert len(result.sections.work_experience.issues) == 2
