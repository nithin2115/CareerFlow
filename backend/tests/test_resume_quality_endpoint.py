import pytest
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from app.main import app
from app.core.auth import get_current_user
from app.core.database import get_db
from sqlalchemy import select
from app.models.user import User, UserRole
from app.models.candidate_profile import CandidateProfile
from app.models.resume import Resume
from app.models.resume_analysis import ResumeAnalysis

from app.schemas.resume_quality_ai import (
    ResumeQualityAIFeedback,
)


# --------------------------------------------------
# Test application lifespan
# --------------------------------------------------

@asynccontextmanager
async def lifespan_override(app):
    app.state.groq_client = None
    yield


# --------------------------------------------------
# Candidate fixture
# --------------------------------------------------

@pytest.fixture
def test_candidate(db_session):
    user = User(
        username="quality_test_candidate",
        name="Quality Test Candidate",
        email="quality_test_candidate@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(user)
    db_session.flush()

    return user


# --------------------------------------------------
# FastAPI TestClient fixture
# --------------------------------------------------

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


# --------------------------------------------------
# Candidate resume and analysis fixture
# --------------------------------------------------

@pytest.fixture
def candidate_resume(db_session, test_candidate):
    profile = CandidateProfile(
        user_id=test_candidate.id
    )

    db_session.add(profile)
    db_session.flush()

    resume = Resume(
        candidate_profile_id=profile.id,
        original_filename="endpoint_test_resume.pdf",
        file_path="test/endpoint_test_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(resume)
    db_session.flush()

    analysis = ResumeAnalysis(
        resume_id=resume.id,
        analysis_version=1,
        analysis_data={
            "professional_summary": "Python developer",
            "skills": ["Python", "SQL", "Django"],
            "education": [
                {
                    "degree": "B.Tech",
                    "field": "CSE",
                }
            ],
            "projects": [
                {
                    "name": "CareerFlow",
                    "description": "AI career platform",
                }
            ],
        },
        model_name="test-model",
    )

    db_session.add(analysis)
    db_session.flush()

    return resume, analysis


# --------------------------------------------------
# Mock AI feedback fixture
# --------------------------------------------------

@pytest.fixture
def mock_ai_feedback():
    return ResumeQualityAIFeedback(
        overall_feedback=(
            "Your resume has a good technical foundation. "
            "Improve project descriptions with measurable results."
        ),
        strengths=[
            "Good Python and SQL technical foundation."
        ],
        improvement_actions=[
            {
                "section": "projects",
                "priority": "high",
                "recommendation": (
                    "Add measurable outcomes to project descriptions."
                ),
                "reason": (
                    "Measurable results help recruiters understand impact."
                ),
                "example": (
                    "Include actual performance improvements achieved."
                ),
            }
        ],
    )


# --------------------------------------------------
# TEST 1: Successful AI feedback
# --------------------------------------------------

def test_quality_check_with_successful_ai_feedback(
    client,
    candidate_resume,
    mock_ai_feedback,
):
    resume, analysis = candidate_resume

    client.app.state.groq_client = object()

    with patch(
        "app.routers.resumes.generate_resume_quality_feedback",
        new_callable=AsyncMock,
    ) as mock_generate:

        mock_generate.return_value = mock_ai_feedback

        response = client.post(
            f"/resumes/{resume.id}/quality-check"
        )

    assert response.status_code == 200

    data = response.json()

    assert data["resume_id"] == resume.id
    assert data["analysis_id"] == analysis.id

    assert isinstance(
        data["completeness_score"],
        int,
    )

    assert data["ai_feedback_status"] == "completed"

    assert data["ai_feedback"] is not None

    assert (
        data["ai_feedback"]["overall_feedback"]
        == mock_ai_feedback.overall_feedback
    )

    mock_generate.assert_awaited_once()


# --------------------------------------------------
# TEST 2: Groq failure
# --------------------------------------------------

def test_quality_check_when_groq_fails(
    client,
    candidate_resume,
    db_session,
):
    resume, analysis = candidate_resume

    client.app.state.groq_client = object()

    with patch(
        "app.routers.resumes.generate_resume_quality_feedback",
        new_callable=AsyncMock,
    ) as mock_generate:

        mock_generate.side_effect = RuntimeError(
            "Groq API unavailable"
        )

        response = client.post(
            f"/resumes/{resume.id}/quality-check"
        )

    assert response.status_code == 200

    data = response.json()

    # Deterministic evaluation must remain available.
    assert data["resume_id"] == resume.id
    assert data["analysis_id"] == analysis.id

    assert isinstance(
        data["completeness_score"],
        int,
    )

    # AI failure must be reported.
    assert data["ai_feedback"] is None
    assert data["ai_feedback_status"] == "failed"

    # Verify the database record.
    from app.services.ai.resume_quality_service_DB import (
        get_quality_evaluation,
    )

    saved = get_quality_evaluation(
        db_session,
        analysis.id,
    )

    assert saved is not None
    assert saved.completeness_score == data["completeness_score"]
    assert saved.ai_feedback_status == "failed"
    assert saved.ai_feedback is None

    mock_generate.assert_awaited_once()

def test_quality_check_preserves_previous_ai_feedback_on_retry_failure(
    client,
    candidate_resume,
    db_session,
    mock_ai_feedback,
):
    resume, analysis = candidate_resume

    from app.services.ai.resume_quality_service_DB import (
        save_quality_evaluation,
        update_resume_quality_ai_feedback,
        get_quality_evaluation,
    )
    from app.services.ai.resume_quality_evaluator import (
        evaluate_resume_quality,
    )

    # First, create a deterministic quality evaluation.
    evaluation = evaluate_resume_quality(
        analysis_data=analysis.analysis_data,
        resume_id=resume.id,
        analysis_id=analysis.id,
        is_fresher=True,
    )

    save_quality_evaluation(db_session, evaluation)

    # Simulate feedback successfully generated earlier.
    update_resume_quality_ai_feedback(
        db_session,
        analysis.id,
        mock_ai_feedback,
        "completed",
    )
    db_session.commit()

    previous_feedback = mock_ai_feedback.model_dump(mode="json")
    previous_score = evaluation.completeness_score

    # Now simulate a failed AI retry.
    client.app.state.groq_client = object()

    with patch(
        "app.routers.resumes.generate_resume_quality_feedback",
        new_callable=AsyncMock,
    ) as mock_generate:
        mock_generate.side_effect = RuntimeError(
            "Groq API unavailable"
        )

        response = client.post(
            f"/resumes/{resume.id}/quality-check"
        )

    assert response.status_code == 200

    data = response.json()

    # Deterministic score must remain unchanged.
    assert data["completeness_score"] == previous_score

    # Previous feedback must be preserved.
    assert data["ai_feedback"] == previous_feedback

    # Latest AI attempt must be marked as failed.
    assert data["ai_feedback_status"] == "failed"

    saved = get_quality_evaluation(
        db_session,
        analysis.id,
    )

    assert saved is not None
    assert saved.ai_feedback == previous_feedback
    assert saved.ai_feedback_status == "failed"

    mock_generate.assert_awaited_once()

def test_quality_check_when_groq_client_is_missing(
    client,
    candidate_resume,
    db_session,
):
    resume, analysis = candidate_resume

    # Simulate Groq client not being initialized.
    client.app.state.groq_client = None

    response = client.post(
        f"/resumes/{resume.id}/quality-check"
    )

    assert response.status_code == 200

    data = response.json()

    # Deterministic evaluation must still succeed.
    assert data["resume_id"] == resume.id
    assert data["analysis_id"] == analysis.id
    assert isinstance(data["completeness_score"], int)

    # AI feedback should report unavailable status.
    assert data["ai_feedback"] is None
    assert data["ai_feedback_status"] == "failed"

    # Verify database persistence.
    from app.services.ai.resume_quality_service_DB import (
        get_quality_evaluation,
    )

    saved = get_quality_evaluation(
        db_session,
        analysis.id,
    )

    assert saved is not None
    assert saved.completeness_score == data["completeness_score"]
    assert saved.ai_feedback_status == "failed"
    assert saved.ai_feedback is None

def test_candidate_cannot_access_another_candidates_resume(
    client,
    db_session,
):
    # Create the authenticated candidate's profile (Candidate A).
    authenticated_user = db_session.scalar(
        select(User).where(
            User.username == "quality_test_candidate"
        )
    )

    authenticated_profile = CandidateProfile(
        user_id=authenticated_user.id
    )

    db_session.add(authenticated_profile)
    db_session.flush()
    # Create another candidate.
    another_user = User(
        username="another_candidate",
        name="Another Candidate",
        email="another_candidate@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(another_user)
    db_session.flush()

    # Create their profile.
    another_profile = CandidateProfile(
        user_id=another_user.id
    )

    db_session.add(another_profile)
    db_session.flush()

    # Create their resume.
    another_resume = Resume(
        candidate_profile_id=another_profile.id,
        original_filename="another_resume.pdf",
        file_path="test/another_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(another_resume)
    db_session.flush()

    # Candidate A attempts to access Candidate B's resume.
    response = client.post(
        f"/resumes/{another_resume.id}/quality-check"
    )

    assert response.status_code == 404

    assert response.json()["detail"] == "Resume not found."
