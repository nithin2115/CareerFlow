
from app.services.ai.resume_job_match_engine import (
    calculate_resume_job_match,
)


def test_resume_job_match_basic():
    analysis_data = {
        "skills": [
            {"name": "Python", "category": "Programming"},
            {"name": "SQL", "category": "Database"},
            {"name": "FastAPI", "category": "Framework"},
        ],
        "work_experience": [],
        "education": [
            {
                "degree": "B.Tech",
                "field_of_study": "Computer Science",
            }
        ],
    }

    requirement_data = {
        "required_skills": [
            {"name": "Python", "category": "Programming"},
            {"name": "SQL", "category": "Database"},
            {"name": "Java", "category": "Programming"},
        ],
        "preferred_skills": [
            {"name": "FastAPI", "category": "Framework"},
            {"name": "Docker", "category": "DevOps"},
        ],
        "experience": {},
        "education_requirements": [
            {
                "qualification": "B.Tech",
                "field_of_study": "Computer Science",
                "importance": "required",
            }
        ],
    }

    result = calculate_resume_job_match(
        analysis_data,
        requirement_data,
    )

    assert result.overall_match_score == 67.65
    assert len(result.matching_required_skills) == 2
    assert len(result.missing_required_skills) == 1
    assert len(result.matching_preferred_skills) == 1
    assert len(result.missing_preferred_skills) == 1
    assert result.education_match.status == "meets_requirement"


def test_no_requirements_returns_zero():
    result = calculate_resume_job_match(
        {"skills": [], "work_experience": [], "education": []},
        {
            "required_skills": [],
            "preferred_skills": [],
            "experience": {},
            "education_requirements": [],
        },
    )

    assert result.overall_match_score == 0.0


def test_skill_matching_is_case_insensitive():
    result = calculate_resume_job_match(
        {"skills": [{"name": "PYTHON"}]},
        {
            "required_skills": [{"name": "Python"}],
            "preferred_skills": [],
            "experience": {},
            "education_requirements": [],
        },
    )

    assert len(result.matching_required_skills) == 1
    assert result.overall_match_score == 100.0


def test_missing_resume_skills_are_not_invented():
    result = calculate_resume_job_match(
        {"skills": []},
        {
            "required_skills": [{"name": "Python"}],
            "preferred_skills": [],
            "experience": {},
            "education_requirements": [],
        },
    )

    assert len(result.missing_required_skills) == 1
    assert result.missing_required_skills[0].name == "Python"
    assert result.overall_match_score == 0.0
