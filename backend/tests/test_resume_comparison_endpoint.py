
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.core.auth import get_current_user
from app.core.database import get_db

from app.models.user import User, UserRole
from app.models.candidate_profile import CandidateProfile
from app.models.resume import Resume
from app.models.resume_analysis import ResumeAnalysis
from app.models.resume_ats_analysis import ResumeATSAnalysis
from app.models.resume_quality import ResumeQuality
from app.models.resume_comparison import ResumeComparison

from app.schemas.resume_comparison import (
    ResumeComparisonResult,
    ResumeComparisonAISummary,
)

from app.services.ai.resume_comparison_service import (
    compare_resume_analyses,
)

from app.services.ai.resume_comparison_ai import (
    generate_resume_comparison_summary,
)

from app.services.ai.resume_comparison_service_DB import (
    save_resume_comparison,
    update_resume_comparison_ai_summary,
    get_resume_comparison_by_id,
    get_resume_comparison_history,
)


# ---------------------------------------------------------
# LIFESPAN
# ---------------------------------------------------------

from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan_override(app):
    app.state.groq_client = None
    yield


# ---------------------------------------------------------
# COMPARISON TEST DATA
# ---------------------------------------------------------

@pytest.fixture
def old_analysis_data():
    return {
        "professional_summary": "Python developer.",
        "skills": [
            {
                "name": "Python",
                "category": "Programming",
                "evidence": "Professional experience",
            },
            {
                "name": "SQL",
                "category": "Database",
                "evidence": "Project experience",
            },
        ],
        "work_experience": [
            {
                "company": "ABC Technologies",
                "job_title": "Python Developer",
                "start_date": "2024-01",
                "end_date": "2025-01",
                "responsibilities": ["Developed backend APIs"],
                "technologies": ["Python"],
            }
        ],
        "projects": [
            {
                "name": "Portfolio",
                "description": "Personal portfolio website",
                "technologies": ["HTML", "CSS"],
            }
        ],
        "education": [],
        "certifications": [],
    }


@pytest.fixture
def new_analysis_data():
    return {
        "professional_summary": "Python backend developer with API experience.",
        "skills": [
            {
                "name": "Python",
                "category": "Programming",
                "evidence": "Professional experience",
            },
            {
                "name": "SQL",
                "category": "Database",
                "evidence": "Project experience",
            },
            {
                "name": "FastAPI",
                "category": "Framework",
                "evidence": "CareerFlow project",
            },
        ],
        "work_experience": [
            {
                "company": "ABC Technologies",
                "job_title": "Python Developer",
                "start_date": "2024-01",
                "end_date": "2025-01",
                "responsibilities": [
                    "Developed backend APIs",
                    "Implemented REST endpoints",
                ],
                "technologies": ["Python", "FastAPI"],
            }
        ],
        "projects": [
            {
                "name": "CareerFlow",
                "description": "AI-powered career platform",
                "technologies": ["Python", "FastAPI", "PostgreSQL"],
            }
        ],
        "education": [],
        "certifications": [],
    }


@pytest.fixture
def old_analysis(old_analysis_data):
    return SimpleNamespace(
        id=101,
        resume_id=1,
        analysis_version=1,
        analysis_data=old_analysis_data,
    )


@pytest.fixture
def new_analysis(new_analysis_data):
    return SimpleNamespace(
        id=102,
        resume_id=2,
        analysis_version=1,
        analysis_data=new_analysis_data,
    )


@pytest.fixture
def historical_old_analysis(old_analysis_data):
    return SimpleNamespace(
        id=201,
        resume_id=1,
        analysis_version=1,
        analysis_data=old_analysis_data,
    )


@pytest.fixture
def historical_new_analysis(new_analysis_data):
    return SimpleNamespace(
        id=202,
        resume_id=1,
        analysis_version=2,
        analysis_data=new_analysis_data,
    )


@pytest.fixture
def old_ats_evaluation():
    return SimpleNamespace(ats_score=65.0)


@pytest.fixture
def new_ats_evaluation():
    return SimpleNamespace(ats_score=85.0)


@pytest.fixture
def old_quality_evaluation():
    return SimpleNamespace(completeness_score=60.0)


@pytest.fixture
def new_quality_evaluation():
    return SimpleNamespace(completeness_score=90.0)


# ---------------------------------------------------------
# DETERMINISTIC COMPARISON SERVICE TESTS
# ---------------------------------------------------------

def test_compare_different_resumes_success(
    old_analysis,
    new_analysis,
    old_ats_evaluation,
    new_ats_evaluation,
    old_quality_evaluation,
    new_quality_evaluation,
):
    result = compare_resume_analyses(
        old_analysis=old_analysis,
        new_analysis=new_analysis,
        old_ats_evaluation=old_ats_evaluation,
        new_ats_evaluation=new_ats_evaluation,
        old_quality_evaluation=old_quality_evaluation,
        new_quality_evaluation=new_quality_evaluation,
        comparison_type="different_resumes",
    )

    assert isinstance(result, ResumeComparisonResult)
    assert result.old_resume_id == 1
    assert result.new_resume_id == 2
    assert result.old_analysis_id == 101
    assert result.new_analysis_id == 102

    assert "FastAPI" in result.skills.added
    assert "Python" in result.skills.unchanged

    assert result.ats_score.old_score == 65.0
    assert result.ats_score.new_score == 85.0
    assert result.ats_score.difference == 20.0

    assert result.quality_score.old_score == 60.0
    assert result.quality_score.new_score == 90.0
    assert result.quality_score.difference == 30.0


def test_compare_historical_analyses_success(
    historical_old_analysis,
    historical_new_analysis,
):
    result = compare_resume_analyses(
        old_analysis=historical_old_analysis,
        new_analysis=historical_new_analysis,
        comparison_type="historical_analyses",
    )

    assert result.comparison_type == "historical_analyses"
    assert result.old_resume_id == result.new_resume_id == 1
    assert result.old_analysis_version == 1
    assert result.new_analysis_version == 2


def test_compare_missing_evaluations(
    old_analysis,
    new_analysis,
):
    result = compare_resume_analyses(
        old_analysis=old_analysis,
        new_analysis=new_analysis,
        comparison_type="different_resumes",
    )

    assert result.ats_score.status == "unavailable"
    assert result.ats_score.old_score is None
    assert result.ats_score.new_score is None

    assert result.quality_score.status == "unavailable"
    assert result.quality_score.old_score is None
    assert result.quality_score.new_score is None


def test_reject_same_resume_for_different_resume_comparison(
    old_analysis,
):
    another_analysis = SimpleNamespace(
        id=103,
        resume_id=old_analysis.resume_id,
        analysis_version=2,
        analysis_data=old_analysis.analysis_data,
    )

    with pytest.raises(ValueError):
        compare_resume_analyses(
            old_analysis=old_analysis,
            new_analysis=another_analysis,
            comparison_type="different_resumes",
        )


def test_reject_different_resumes_for_historical_comparison(
    old_analysis,
    new_analysis,
):
    with pytest.raises(ValueError):
        compare_resume_analyses(
            old_analysis=old_analysis,
            new_analysis=new_analysis,
            comparison_type="historical_analyses",
        )


def test_reject_same_analysis(
    old_analysis,
):
    with pytest.raises(ValueError):
        compare_resume_analyses(
            old_analysis=old_analysis,
            new_analysis=old_analysis,
            comparison_type="different_resumes",
        )


def test_reject_invalid_comparison_type(
    old_analysis,
    new_analysis,
):
    with pytest.raises(ValueError):
        compare_resume_analyses(
            old_analysis=old_analysis,
            new_analysis=new_analysis,
            comparison_type="invalid",
        )

# =========================================================
# 2. AI SUMMARY SERVICE TESTS
# =========================================================

@pytest.fixture
def comparison_result(
    old_analysis,
    new_analysis,
    old_ats_evaluation,
    new_ats_evaluation,
    old_quality_evaluation,
    new_quality_evaluation,
):
    return compare_resume_analyses(
        old_analysis=old_analysis,
        new_analysis=new_analysis,
        old_ats_evaluation=old_ats_evaluation,
        new_ats_evaluation=new_ats_evaluation,
        old_quality_evaluation=old_quality_evaluation,
        new_quality_evaluation=new_quality_evaluation,
        comparison_type="different_resumes",
    )


@pytest.fixture
def valid_ai_summary():
    return {
        "overall_summary": (
            "The updated resume demonstrates stronger backend "
            "development skills and improved project details."
        ),
        "key_improvements": [
            "Added FastAPI to the skills section.",
            "Added REST API responsibilities.",
            "Improved project descriptions.",
        ],
        "remaining_gaps": [
            "Additional measurable achievements could improve the resume."
        ],
        "recommendations": [
            "Include measurable outcomes where supported by actual experience.",
            "Continue documenting relevant technical projects.",
        ],
    }


@pytest.mark.asyncio
async def test_ai_comparison_summary_success(
    comparison_result,
    valid_ai_summary,
):
    with patch(
        "app.services.ai.resume_comparison_ai.generate_response",
        new_callable=AsyncMock,
        return_value=json.dumps(valid_ai_summary),
    ):
        result = await generate_resume_comparison_summary(
            client=AsyncMock(),
            comparison_result=comparison_result,
        )

    assert isinstance(result, ResumeComparisonAISummary)
    assert result.overall_summary
    assert len(result.key_improvements) == 3
    assert len(result.remaining_gaps) == 1
    assert len(result.recommendations) == 2


@pytest.mark.asyncio
async def test_ai_comparison_summary_invalid_json(
    comparison_result,
):
    with patch(
        "app.services.ai.resume_comparison_ai.generate_response",
        new_callable=AsyncMock,
        return_value="Invalid JSON response",
    ):
        with pytest.raises((ValueError, RuntimeError)):
            await generate_resume_comparison_summary(
                client=AsyncMock(),
                comparison_result=comparison_result,
            )


@pytest.mark.asyncio
async def test_ai_comparison_summary_invalid_schema(
    comparison_result,
):
    invalid_response = {
        "overall_summary": "Too short",
        "unexpected_field": "invalid",
    }

    with patch(
        "app.services.ai.resume_comparison_ai.generate_response",
        new_callable=AsyncMock,
        return_value=json.dumps(invalid_response),
    ):
        with pytest.raises((ValueError, RuntimeError)):
            await generate_resume_comparison_summary(
                client=AsyncMock(),
                comparison_result=comparison_result,
            )


@pytest.mark.asyncio
async def test_ai_comparison_summary_groq_failure(
    comparison_result,
):
    with patch(
        "app.services.ai.resume_comparison_ai.generate_response",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Groq unavailable"),
    ):
        with pytest.raises(RuntimeError):
            await generate_resume_comparison_summary(
                client=AsyncMock(),
                comparison_result=comparison_result,
            )


@pytest.mark.asyncio
async def test_ai_comparison_summary_rejects_empty_input():
    with pytest.raises((ValueError, RuntimeError)):
        await generate_resume_comparison_summary(
            client=AsyncMock(),
            comparison_result=None,
        )

# =========================================================
# 3. DATABASE TEST FIXTURES
# =========================================================

@pytest.fixture
def db_comparison_records(db_session):
    user = User(
        username="comparison_candidate",
        name="Comparison Candidate",
        email="comparison_candidate@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(user)
    db_session.flush()

    profile = CandidateProfile(user_id=user.id)

    db_session.add(profile)
    db_session.flush()

    old_resume = Resume(
        candidate_profile_id=profile.id,
        original_filename="old_resume.pdf",
        file_path="test/old_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    new_resume = Resume(
        candidate_profile_id=profile.id,
        original_filename="new_resume.pdf",
        file_path="test/new_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add_all([old_resume, new_resume])
    db_session.flush()

    old_analysis = ResumeAnalysis(
        resume_id=old_resume.id,
        analysis_version=1,
        analysis_data={
            "professional_summary": "Python developer.",
            "skills": [
                {
                    "name": "Python",
                    "category": "Programming",
                    "evidence": "Project experience",
                }
            ],
            "work_experience": [],
            "projects": [],
            "education": [],
            "certifications": [],
        },
        model_name="test-model",
    )

    new_analysis = ResumeAnalysis(
        resume_id=new_resume.id,
        analysis_version=1,
        analysis_data={
            "professional_summary": "Python backend developer.",
            "skills": [
                {
                    "name": "Python",
                    "category": "Programming",
                    "evidence": "Project experience",
                },
                {
                    "name": "FastAPI",
                    "category": "Framework",
                    "evidence": "CareerFlow project",
                },
            ],
            "work_experience": [],
            "projects": [],
            "education": [],
            "certifications": [],
        },
        model_name="test-model",
    )

    db_session.add_all([old_analysis, new_analysis])
    db_session.flush()

    return {
        "user": user,
        "profile": profile,
        "old_resume": old_resume,
        "new_resume": new_resume,
        "old_analysis": old_analysis,
        "new_analysis": new_analysis,
    }


@pytest.fixture
def db_comparison_result(db_comparison_records):
    records = db_comparison_records

    return compare_resume_analyses(
        old_analysis=records["old_analysis"],
        new_analysis=records["new_analysis"],
        comparison_type="different_resumes",
    )


@pytest.fixture
def db_ai_summary(valid_ai_summary):
    return ResumeComparisonAISummary.model_validate(
        valid_ai_summary
    )

# =========================================================
# 4. DATABASE SERVICE TESTS
# =========================================================

def test_save_resume_comparison(
    db_session,
    db_comparison_result,
):
    record = save_resume_comparison(
        db=db_session,
        comparison_result=db_comparison_result,
        ai_summary_status="failed",
    )

    assert isinstance(record, ResumeComparison)
    assert record.comparison_result["comparison_type"] == (
        "different_resumes"
    )
    assert record.ai_summary is None
    assert record.ai_summary_status == "failed"


def test_save_resume_comparison_with_ai_summary(
    db_session,
    db_comparison_result,
    db_ai_summary,
):
    record = save_resume_comparison(
        db=db_session,
        comparison_result=db_comparison_result,
        ai_summary=db_ai_summary,
        ai_summary_status="completed",
        model_name="test-groq-model",
    )

    assert record.ai_summary_status == "completed"
    assert record.model_name == "test-groq-model"
    assert record.ai_summary["overall_summary"]


def test_update_resume_comparison_ai_summary(
    db_session,
    db_comparison_result,
    db_ai_summary,
):
    record = save_resume_comparison(
        db=db_session,
        comparison_result=db_comparison_result,
        ai_summary_status="failed",
    )

    updated = update_resume_comparison_ai_summary(
        db=db_session,
        comparison_id=record.id,
        ai_summary=db_ai_summary,
        status="completed",
        model_name="test-groq-model",
    )

    assert updated.id == record.id
    assert updated.ai_summary_status == "completed"
    assert updated.ai_summary["overall_summary"]
    assert updated.model_name == "test-groq-model"


def test_get_resume_comparison_by_id(
    db_session,
    db_comparison_result,
):
    record = save_resume_comparison(
        db=db_session,
        comparison_result=db_comparison_result,
        ai_summary_status="failed",
    )

    retrieved = get_resume_comparison_by_id(
        db=db_session,
        comparison_id=record.id,
    )

    assert retrieved is not None
    assert retrieved.id == record.id
    assert retrieved.old_resume_id == record.old_resume_id
    assert retrieved.new_resume_id == record.new_resume_id


def test_get_resume_comparison_not_found(db_session):
    result = get_resume_comparison_by_id(
        db=db_session,
        comparison_id=999999,
    )

    assert result is None


def test_get_resume_comparison_history(
    db_session,
    db_comparison_records,
    db_comparison_result,
):
    records = db_comparison_records

    save_resume_comparison(
        db=db_session,
        comparison_result=db_comparison_result,
        ai_summary_status="failed",
    )

    history = get_resume_comparison_history(
        db=db_session,
        resume_id=records["old_resume"].id,
        page=1,
        page_size=10,
    )

    assert len(history) == 1
    assert history[0].old_resume_id == records["old_resume"].id


def test_get_resume_comparison_history_pagination(
    db_session,
    db_comparison_records,
    db_comparison_result,
):
    records = db_comparison_records

    for _ in range(3):
        save_resume_comparison(
            db=db_session,
            comparison_result=db_comparison_result,
            ai_summary_status="failed",
        )

    page_one = get_resume_comparison_history(
        db=db_session,
        resume_id=records["old_resume"].id,
        page=1,
        page_size=2,
    )

    page_two = get_resume_comparison_history(
        db=db_session,
        resume_id=records["old_resume"].id,
        page=2,
        page_size=2,
    )

    assert len(page_one) == 2
    assert len(page_two) == 1
    assert page_one[0].id != page_two[0].id


@pytest.mark.parametrize(
    "status",
    ["invalid", "processing", "success"],
)
def test_save_comparison_rejects_invalid_ai_status(
    db_session,
    db_comparison_result,
    status,
):
    with pytest.raises(ValueError):
        save_resume_comparison(
            db=db_session,
            comparison_result=db_comparison_result,
            ai_summary_status=status,
        )


def test_completed_comparison_requires_ai_summary(
    db_session,
    db_comparison_result,
):
    with pytest.raises(ValueError):
        save_resume_comparison(
            db=db_session,
            comparison_result=db_comparison_result,
            ai_summary=None,
            ai_summary_status="completed",
        )

# =========================================================
# 5. COMPARISON API TEST FIXTURES
# =========================================================

@pytest.fixture
def comparison_client(db_session, db_comparison_records):
    test_user = db_comparison_records["user"]

    def override_get_db():
        yield db_session

    def override_get_current_user():
        return test_user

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

# =========================================================
# 6. UPLOADED RESUME COMPARISON API TESTS
# =========================================================

def test_compare_uploaded_resumes_success(
    comparison_client,
    db_comparison_records,
):
    records = db_comparison_records

    response = comparison_client.post(
        f"/resumes/compare/"
        f"{records['old_resume'].id}/"
        f"{records['new_resume'].id}"
    )

    assert response.status_code == 201

    data = response.json()

    assert data["old_resume_id"] == records["old_resume"].id
    assert data["new_resume_id"] == records["new_resume"].id

    assert data["old_analysis_id"] == records["old_analysis"].id
    assert data["new_analysis_id"] == records["new_analysis"].id

    assert data["comparison_result"]["comparison_type"] == (
        "different_resumes"
    )

    assert data["ai_summary"] is None
    assert data["ai_summary_status"] == "failed"

# =========================================================
# 7. HISTORICAL COMPARISON API TESTS
# =========================================================

@pytest.fixture
def historical_comparison_records(
    db_session,
    db_comparison_records,
    new_analysis_data,
):
    records = db_comparison_records

    second_analysis = ResumeAnalysis(
        resume_id=records["old_resume"].id,
        analysis_version=2,
        analysis_data=new_analysis_data,
        model_name="test-model",
    )

    db_session.add(second_analysis)
    db_session.flush()

    return {
        **records,
        "historical_new_analysis": second_analysis,
    }


def test_historical_comparison_success(
    comparison_client,
    historical_comparison_records,
):
    records = historical_comparison_records

    response = comparison_client.post(
        f"/resumes/compare-analyses/"
        f"{records['old_analysis'].id}/"
        f"{records['historical_new_analysis'].id}"
    )

    assert response.status_code == 201

    data = response.json()

    assert data["comparison_result"]["comparison_type"] == (
        "historical_analyses"
    )
    assert data["old_resume_id"] == records["old_resume"].id
    assert data["new_resume_id"] == records["old_resume"].id
    assert data["old_analysis_id"] == records["old_analysis"].id
    assert (
        data["new_analysis_id"]
        == records["historical_new_analysis"].id
    )


def test_historical_comparison_rejects_different_resumes(
    comparison_client,
    db_comparison_records,
):
    records = db_comparison_records

    response = comparison_client.post(
        f"/resumes/compare-analyses/"
        f"{records['old_analysis'].id}/"
        f"{records['new_analysis'].id}"
    )

    assert response.status_code == 422


def test_historical_comparison_rejects_same_analysis(
    comparison_client,
    db_comparison_records,
):
    analysis_id = db_comparison_records["old_analysis"].id

    response = comparison_client.post(
        f"/resumes/compare-analyses/"
        f"{analysis_id}/{analysis_id}"
    )

    assert response.status_code == 422


def test_historical_comparison_missing_analysis(
    comparison_client,
    db_comparison_records,
):
    analysis_id = db_comparison_records["old_analysis"].id

    response = comparison_client.post(
        f"/resumes/compare-analyses/"
        f"{analysis_id}/999999"
    )

    assert response.status_code == 404


def test_historical_comparison_missing_resume_owner(
    comparison_client,
    db_session,
    db_comparison_records,
):
    records = db_comparison_records

    other_user = User(
        username="comparison_other_candidate",
        name="Other Candidate",
        email="comparison_other@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(other_user)
    db_session.flush()

    other_profile = CandidateProfile(user_id=other_user.id)
    db_session.add(other_profile)
    db_session.flush()

    other_resume = Resume(
        candidate_profile_id=other_profile.id,
        original_filename="private_resume.pdf",
        file_path="test/private_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(other_resume)
    db_session.flush()

    other_analysis = ResumeAnalysis(
        resume_id=other_resume.id,
        analysis_version=1,
        analysis_data=records["old_analysis"].analysis_data,
        model_name="test-model",
    )

    db_session.add(other_analysis)
    db_session.flush()

    # The analyses belong to different resumes, so this request
    # must not produce a comparison.
    response = comparison_client.post(
        f"/resumes/compare-analyses/"
        f"{records['old_analysis'].id}/{other_analysis.id}"
    )

    assert response.status_code == 422


# =========================================================
# 8. COMPARISON HISTORY API TESTS
# =========================================================

def test_comparison_history_success(
    comparison_client,
    db_session,
    db_comparison_records,
    db_comparison_result,
):
    records = db_comparison_records

    saved = save_resume_comparison(
        db=db_session,
        comparison_result=db_comparison_result,
        ai_summary_status="failed",
    )

    response = comparison_client.get(
        f"/resumes/{records['old_resume'].id}/comparison-history"
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["id"] == saved.id


def test_comparison_history_includes_comparison_as_new_resume(
    comparison_client,
    db_session,
    db_comparison_records,
    db_comparison_result,
):
    records = db_comparison_records

    saved = save_resume_comparison(
        db=db_session,
        comparison_result=db_comparison_result,
        ai_summary_status="failed",
    )

    response = comparison_client.get(
        f"/resumes/{records['new_resume'].id}/comparison-history"
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["id"] == saved.id


@pytest.mark.parametrize(
    "page,page_size",
    [
        (0, 10),
        (-1, 10),
        (1, 0),
        (1, 101),
    ],
)
def test_comparison_history_invalid_pagination(
    comparison_client,
    db_comparison_records,
    page,
    page_size,
):
    resume_id = db_comparison_records["old_resume"].id

    response = comparison_client.get(
        f"/resumes/{resume_id}/comparison-history",
        params={
            "page": page,
            "page_size": page_size,
        },
    )

    assert response.status_code == 422


def test_comparison_history_resume_not_found(comparison_client):
    response = comparison_client.get(
        "/resumes/999999/comparison-history"
    )

    assert response.status_code == 404


def test_candidate_cannot_view_another_candidates_comparison_history(
    comparison_client,
    db_session,
):
    other_user = User(
        username="comparison_history_other",
        name="Other History Candidate",
        email="comparison_history_other@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(other_user)
    db_session.flush()

    other_profile = CandidateProfile(user_id=other_user.id)
    db_session.add(other_profile)
    db_session.flush()

    other_resume = Resume(
        candidate_profile_id=other_profile.id,
        original_filename="other_history_resume.pdf",
        file_path="test/other_history_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(other_resume)
    db_session.flush()

    response = comparison_client.get(
        f"/resumes/{other_resume.id}/comparison-history"
    )

    assert response.status_code == 404


# =========================================================
# 9. COMPARISON DETAIL API TESTS
# =========================================================

def test_comparison_detail_success(
    comparison_client,
    db_session,
    db_comparison_records,
    db_comparison_result,
):
    records = db_comparison_records

    saved = save_resume_comparison(
        db=db_session,
        comparison_result=db_comparison_result,
        ai_summary_status="failed",
    )

    response = comparison_client.get(
        f"/resumes/{records['old_resume'].id}/comparisons/{saved.id}"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == saved.id
    assert data["old_resume_id"] == records["old_resume"].id
    assert data["new_resume_id"] == records["new_resume"].id
    assert data["comparison_result"]["comparison_type"] == (
        "different_resumes"
    )


def test_comparison_detail_accessible_from_new_resume(
    comparison_client,
    db_session,
    db_comparison_records,
    db_comparison_result,
):
    records = db_comparison_records

    saved = save_resume_comparison(
        db=db_session,
        comparison_result=db_comparison_result,
        ai_summary_status="failed",
    )

    response = comparison_client.get(
        f"/resumes/{records['new_resume'].id}/comparisons/{saved.id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == saved.id


def test_comparison_detail_not_found(comparison_client, db_comparison_records):
    resume_id = db_comparison_records["old_resume"].id

    response = comparison_client.get(
        f"/resumes/{resume_id}/comparisons/999999"
    )

    assert response.status_code == 404


def test_comparison_detail_does_not_belong_to_resume(
    comparison_client,
    db_session,
    db_comparison_records,
    db_comparison_result,
):
    records = db_comparison_records

    unrelated_resume = Resume(
        candidate_profile_id=records["profile"].id,
        original_filename="unrelated_resume.pdf",
        file_path="test/unrelated_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(unrelated_resume)
    db_session.flush()

    saved = save_resume_comparison(
        db=db_session,
        comparison_result=db_comparison_result,
        ai_summary_status="failed",
    )

    response = comparison_client.get(
        f"/resumes/{unrelated_resume.id}/comparisons/{saved.id}"
    )

    assert response.status_code == 404


def test_candidate_cannot_view_another_candidates_comparison_detail(
    comparison_client,
    db_session,
    db_comparison_records,
    db_comparison_result,
):
    records = db_comparison_records

    saved = save_resume_comparison(
        db=db_session,
        comparison_result=db_comparison_result,
        ai_summary_status="failed",
    )

    other_user = User(
        username="comparison_detail_other",
        name="Other Detail Candidate",
        email="comparison_detail_other@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(other_user)
    db_session.flush()

    other_profile = CandidateProfile(user_id=other_user.id)
    db_session.add(other_profile)
    db_session.flush()

    other_resume = Resume(
        candidate_profile_id=other_profile.id,
        original_filename="private_detail_resume.pdf",
        file_path="test/private_detail_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(other_resume)
    db_session.flush()

    response = comparison_client.get(
        f"/resumes/{other_resume.id}/comparisons/{saved.id}"
    )

    assert response.status_code == 404


# =========================================================
# 10. GROQ INTEGRATION AND FAILURE TESTS
# =========================================================

def test_comparison_endpoint_groq_success(
    comparison_client,
    db_comparison_records,
    valid_ai_summary,
):
    records = db_comparison_records

    ai_result = ResumeComparisonAISummary.model_validate(
        valid_ai_summary
    )

    comparison_client.app.state.groq_client = object()

    with patch(
        "app.routers.resumes.generate_resume_comparison_summary",
        new_callable=AsyncMock,
        return_value=ai_result,
    ):
        response = comparison_client.post(
            f"/resumes/compare/"
            f"{records['old_resume'].id}/"
            f"{records['new_resume'].id}"
        )

    assert response.status_code == 201

    data = response.json()

    assert data["ai_summary_status"] == "completed"
    assert data["ai_summary"]["overall_summary"]
    assert data["model_name"]


def test_comparison_endpoint_groq_failure_preserves_result(
    comparison_client,
    db_comparison_records,
):
    records = db_comparison_records

    comparison_client.app.state.groq_client = object()

    with patch(
        "app.routers.resumes.generate_resume_comparison_summary",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Groq unavailable"),
    ):
        response = comparison_client.post(
            f"/resumes/compare/"
            f"{records['old_resume'].id}/"
            f"{records['new_resume'].id}"
        )

    assert response.status_code == 201

    data = response.json()

    assert data["comparison_result"] is not None
    assert data["ai_summary"] is None
    assert data["ai_summary_status"] == "failed"


def test_comparison_endpoint_without_groq_preserves_result(
    comparison_client,
    db_comparison_records,
):
    records = db_comparison_records

    comparison_client.app.state.groq_client = None

    response = comparison_client.post(
        f"/resumes/compare/"
        f"{records['old_resume'].id}/"
        f"{records['new_resume'].id}"
    )

    assert response.status_code == 201

    data = response.json()

    assert data["comparison_result"] is not None
    assert data["ai_summary_status"] == "failed"


# =========================================================
# 11. UPLOADED RESUME COMPARISON EDGE CASES
# =========================================================

def test_uploaded_comparison_rejects_same_resume(
    comparison_client,
    db_comparison_records,
):
    resume_id = db_comparison_records["old_resume"].id

    response = comparison_client.post(
        f"/resumes/compare/{resume_id}/{resume_id}"
    )

    assert response.status_code == 422


def test_uploaded_comparison_resume_not_found(
    comparison_client,
    db_comparison_records,
):
    old_resume_id = db_comparison_records["old_resume"].id

    response = comparison_client.post(
        f"/resumes/compare/{old_resume_id}/999999"
    )

    assert response.status_code == 404


def test_uploaded_comparison_without_analysis(
    comparison_client,
    db_session,
    db_comparison_records,
):
    records = db_comparison_records

    db_session.delete(records["new_analysis"])
    db_session.flush()

    response = comparison_client.post(
        f"/resumes/compare/"
        f"{records['old_resume'].id}/"
        f"{records['new_resume'].id}"
    )

    assert response.status_code == 409


def test_candidate_cannot_compare_another_candidates_resume(
    comparison_client,
    db_session,
    db_comparison_records,
):
    records = db_comparison_records

    other_user = User(
        username="comparison_private_candidate",
        name="Private Candidate",
        email="comparison_private@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(other_user)
    db_session.flush()

    other_profile = CandidateProfile(user_id=other_user.id)
    db_session.add(other_profile)
    db_session.flush()

    other_resume = Resume(
        candidate_profile_id=other_profile.id,
        original_filename="private_resume.pdf",
        file_path="test/private_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(other_resume)
    db_session.flush()

    other_analysis = ResumeAnalysis(
        resume_id=other_resume.id,
        analysis_version=1,
        analysis_data=records["old_analysis"].analysis_data,
        model_name="test-model",
    )

    db_session.add(other_analysis)
    db_session.flush()

    response = comparison_client.post(
        f"/resumes/compare/"
        f"{records['old_resume'].id}/"
        f"{other_resume.id}"
    )

    assert response.status_code == 404
