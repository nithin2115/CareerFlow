
import pytest

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.core.auth import get_current_user
from app.core.database import get_db

from app.models.user import User, UserRole
from app.models.candidate_profile import CandidateProfile
from app.models.resume import Resume
from app.models.resume_analysis import ResumeAnalysis

from app.schemas.resume_ats_ai import ResumeATSAIFeedback

from app.services.ai.resume_ats_evaluator import evaluate_resume_ats
from app.services.ai.resume_ats_service_DB import (
    save_ats_evaluation,
    update_ats_ai_feedback,
    get_ats_evaluation,
)


@asynccontextmanager
async def lifespan_override(app):
    app.state.groq_client = None
    yield


@pytest.fixture
def test_candidate(db_session):
    user = User(
        username="ats_test_candidate",
        name="ATS Test Candidate",
        email="ats_test_candidate@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(user)
    db_session.flush()

    profile = CandidateProfile(
        user_id=user.id,
    )

    db_session.add(profile)
    db_session.flush()

    return user

@pytest.fixture
def client(db_session, test_candidate):
    def override_get_db():
        yield db_session

    def override_get_current_user():
        return test_candidate

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = (
        override_get_current_user
    )

    app.router.lifespan_context = lifespan_override

    with TestClient(
        app,
        raise_server_exceptions=False,
    ) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    app.state.groq_client = None



@pytest.fixture
def candidate_resume(db_session, test_candidate):
    profile = db_session.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == test_candidate.id
        )
    )

    assert profile is not None

    resume = Resume(
        candidate_profile_id=profile.id,
        original_filename="ats_test_resume.pdf",
        file_path="test/ats_test_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(resume)
    db_session.flush()

    analysis = ResumeAnalysis(
        resume_id=resume.id,
        analysis_version=1,
        analysis_data={
            "contact": {
                "name": "Test Candidate",
                "email": "candidate@example.com",
                "phone": "+919876543210",
            },
            "professional_summary": "Python developer.",
            "skills": [
                {"name": "Python"},
                {"name": "SQL"},
            ],
            "work_experience": [],
            "education": [
                {"degree": "B.Tech"},
            ],
            "projects": [
                {"name": "CareerFlow"},
            ],
            "certifications": [],
        },
        model_name="test-model",
    )

    db_session.add(analysis)
    db_session.flush()

    return resume, analysis

@pytest.fixture
def ats_pdf(tmp_path, candidate_resume):
    resume, analysis = candidate_resume

    pdf_path = tmp_path / "ats_test_resume.pdf"
    pdf_path.write_bytes(
        b"%PDF-1.4\n% ATS endpoint test file\n"
    )

    resume.file_path = str(pdf_path)

    return resume, analysis

@pytest.fixture
def extraction_data():
    resume_text = """
    Test Candidate
    candidate@example.com
    +919876543210

    Professional Summary
    Python developer.

    Technical Skills
    Python, SQL

    Education
    B.Tech

    Projects
    CareerFlow

    Certifications
    Python Certification
    """

    return {
        "text": resume_text,
        "total_pages": 1,
        "pages_with_text": 1,
        "text_length": len(resume_text),
        "extraction_issues": [],
    }


@pytest.fixture
def mock_ai_feedback():
    return ResumeATSAIFeedback(
        overall_feedback=(
            "Your resume has good ATS compatibility. "
            "A few improvements can make section recognition clearer."
        ),
        strengths=[
            "Your resume uses recognizable section headings."
        ],
        improvement_actions=[
            {
                "section": "skills",
                "priority": "medium",
                "recommendation": (
                    "Use a clear and consistent technical skills heading."
                ),
                "reason": (
                    "Standard headings help ATS software identify skills."
                ),
                "example": "Technical Skills",
            }
        ],
    )


def test_ats_check_with_successful_ai_feedback(
    client,
    ats_pdf,
    extraction_data,
    mock_ai_feedback,
):
    resume, analysis = ats_pdf

    client.app.state.groq_client = object()

    with patch(
        "app.routers.resumes.extract_resume_document",
        return_value=extraction_data,
    ), patch(
        "app.routers.resumes.generate_resume_ats_feedback",
        new_callable=AsyncMock,
    ) as mock_generate:

        mock_generate.return_value = mock_ai_feedback

        response = client.post(
            f"/resumes/{resume.id}/ats-check"
        )

    assert response.status_code == 200

    data = response.json()

    assert data["resume_id"] == resume.id
    assert data["analysis_id"] == analysis.id
    assert 0 <= data["ats_score"] <= 100

    assert data["ai_feedback_status"] == "completed"
    assert data["ai_feedback"] is not None

    assert (
        data["ai_feedback"]["overall_feedback"]
        == mock_ai_feedback.overall_feedback
    )

    mock_generate.assert_awaited_once()


def test_ats_check_when_groq_client_is_missing(
    client,
    ats_pdf,
    extraction_data,
    db_session,
):
    resume, analysis = ats_pdf

    client.app.state.groq_client = None

    with patch(
        "app.routers.resumes.extract_resume_document",
        return_value=extraction_data,
    ):
        response = client.post(
            f"/resumes/{resume.id}/ats-check"
        )

    assert response.status_code == 200

    data = response.json()

    assert data["resume_id"] == resume.id
    assert data["analysis_id"] == analysis.id
    assert isinstance(data["ats_score"], int)

    assert data["ai_feedback"] is None
    assert data["ai_feedback_status"] == "failed"

    saved = get_ats_evaluation(
        db=db_session,
        analysis_id=analysis.id,
    )

    assert saved is not None
    assert saved.ats_score == data["ats_score"]
    assert saved.ai_feedback_status == "failed"


def test_ats_check_when_groq_fails(
    client,
    ats_pdf,
    extraction_data,
    db_session,
):
    resume, analysis = ats_pdf

    client.app.state.groq_client = object()

    with patch(
        "app.routers.resumes.extract_resume_document",
        return_value=extraction_data,
    ), patch(
        "app.routers.resumes.generate_resume_ats_feedback",
        new_callable=AsyncMock,
    ) as mock_generate:

        mock_generate.side_effect = RuntimeError(
            "Groq API unavailable"
        )

        response = client.post(
            f"/resumes/{resume.id}/ats-check"
        )

    assert response.status_code == 200

    data = response.json()

    assert data["resume_id"] == resume.id
    assert data["analysis_id"] == analysis.id
    assert isinstance(data["ats_score"], int)

    assert data["ai_feedback"] is None
    assert data["ai_feedback_status"] == "failed"

    saved = get_ats_evaluation(
        db=db_session,
        analysis_id=analysis.id,
    )

    assert saved is not None
    assert saved.ats_score == data["ats_score"]
    assert saved.ai_feedback_status == "failed"

    mock_generate.assert_awaited_once()


def test_ats_check_preserves_previous_feedback_on_retry_failure(
    client,
    ats_pdf,
    extraction_data,
    db_session,
):
    resume, analysis = ats_pdf

    previous_feedback = {
        "overall_feedback": (
            "Your resume has good ATS compatibility. "
            "Some improvements are still recommended."
        ),
        "strengths": [
            "Your resume has recognizable section headings."
        ],
        "improvement_actions": [],
    }

    # Create an earlier deterministic evaluation.
    evaluation = evaluate_resume_ats(
        resume_id=resume.id,
        analysis_id=analysis.id,
        resume_text=extraction_data["text"],
        extraction_data=extraction_data,
        analysis_data=analysis.analysis_data,
        is_fresher=True,
    )

    save_ats_evaluation(
        db=db_session,
        evaluation=evaluation,
    )

    # Simulate a previous successful AI feedback response.
    update_ats_ai_feedback(
        db=db_session,
        analysis_id=analysis.id,
        feedback=previous_feedback,
        status="completed",
    )

    db_session.commit()

    previous_score = evaluation.ats_score

    client.app.state.groq_client = object()

    with patch(
        "app.routers.resumes.extract_resume_document",
        return_value=extraction_data,
    ), patch(
        "app.routers.resumes.generate_resume_ats_feedback",
        new_callable=AsyncMock,
    ) as mock_generate:

        mock_generate.side_effect = RuntimeError(
            "Groq retry failed"
        )

        response = client.post(
            f"/resumes/{resume.id}/ats-check"
        )

    assert response.status_code == 200

    data = response.json()

    assert data["ats_score"] == previous_score
    assert data["ai_feedback"] == previous_feedback
    assert data["ai_feedback_status"] == "failed"

    saved = get_ats_evaluation(
        db=db_session,
        analysis_id=analysis.id,
    )

    assert saved is not None
    assert saved.ai_feedback == previous_feedback
    assert saved.ai_feedback_status == "failed"

    mock_generate.assert_awaited_once()


def test_ats_check_without_resume_analysis(
    client,
    db_session,
    candidate_resume,
):
    resume, analysis = candidate_resume

    db_session.delete(analysis)
    db_session.flush()

    response = client.post(
        f"/resumes/{resume.id}/ats-check"
    )

    assert response.status_code == 409


def test_ats_check_when_pdf_is_missing(
    client,
    candidate_resume,
):
    resume, analysis = candidate_resume

    response = client.post(
        f"/resumes/{resume.id}/ats-check"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Stored resume file not found."
    )


def test_candidate_cannot_access_another_candidates_resume(
    client,
    db_session,
):
    authenticated_user = db_session.scalar(
        select(User).where(
            User.username == "ats_test_candidate"
        )
    )

    another_user = User(
        username="another_ats_candidate",
        name="Another Candidate",
        email="another_ats_candidate@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(another_user)
    db_session.flush()

    another_profile = CandidateProfile(
        user_id=another_user.id,
    )

    db_session.add(another_profile)
    db_session.flush()

    another_resume = Resume(
        candidate_profile_id=another_profile.id,
        original_filename="another_resume.pdf",
        file_path="test/another_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(another_resume)
    db_session.flush()

    response = client.post(
        f"/resumes/{another_resume.id}/ats-check"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Resume not found."
