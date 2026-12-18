import json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app
from app.core.auth import get_current_user
from app.core.database import get_db

from app.models.user import User, UserRole
from app.models.company import Company
from app.models.jobs import (
    Job,
    JobStatus,
    EmploymentType,
    WorkArrangement,
)
from app.models.candidate_profile import CandidateProfile
from app.models.resume import Resume
from app.models.resume_analysis import ResumeAnalysis
from app.models.resume_tailoring import ResumeTailoring

from app.schemas.resume_tailoring import (
    ResumeTailoringResult,
)

from app.services.ai.resume_tailoring_ai import (
    generate_resume_tailoring_suggestions,
)
from app.services.ai.resume_tailoring_service_DB import (
    save_resume_tailoring,
    get_resume_tailoring_history,
)


# ---------------------------------------------------------
# LIFESPAN
# ---------------------------------------------------------

@asynccontextmanager
async def lifespan_override(app):
    app.state.groq_client = None
    yield


# ---------------------------------------------------------
# TEST DATA
# ---------------------------------------------------------

@pytest.fixture
def analysis_data():
    return {
        "professional_summary": "Python backend developer.",
        "skills": ["Python", "SQL", "FastAPI"],
        "work_experience": [],
        "education": [{"degree": "B.Tech"}],
        "projects": [{"name": "CareerFlow"}],
        "certifications": [],
    }


@pytest.fixture
def job_data():
    return {
        "title": "Python Backend Developer",
        "description": "Develop backend applications using Python.",
        "responsibilities": "Build and maintain REST APIs.",
        "required_skills": "Python, SQL, FastAPI, Docker",
        "experience_min_years": 0,
        "experience_max_years": 2,
    }


@pytest.fixture
def valid_result():
    return {
        "overall_alignment_summary": (
            "The candidate demonstrates relevant Python and SQL "
            "skills for this backend developer position."
        ),
        "matching_skills": ["Python", "SQL", "FastAPI"],
        "skills_not_evidenced": ["Docker"],
        "important_keywords": ["REST APIs"],
        "section_suggestions": [
            {
                "section": "professional_summary",
                "current_content_summary": "Python backend developer.",
                "suggested_change": (
                    "Highlight relevant Python backend and API "
                    "development experience."
                ),
                "reason": (
                    "The job description emphasizes backend API development."
                ),
                "example_rewrite": (
                    "Python developer focused on backend development "
                    "and API design."
                ),
            }
        ],
        "priority_actions": [
            {
                "priority": "high",
                "action": (
                    "Highlight relevant Python and SQL projects."
                ),
                "reason": (
                    "These skills are directly relevant to this position."
                ),
            }
        ],
    }


@pytest.fixture
def tailoring_result(valid_result):
    return ResumeTailoringResult.model_validate(valid_result)


# ---------------------------------------------------------
# CANDIDATE AND RECRUITER FIXTURES
# ---------------------------------------------------------

@pytest.fixture
def test_candidate(db_session):
    user = User(
        username="tailoring_candidate",
        name="Tailoring Candidate",
        email="tailoring_candidate@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(user)
    db_session.flush()

    profile = CandidateProfile(user_id=user.id)

    db_session.add(profile)
    db_session.flush()

    return user


@pytest.fixture
def recruiter_and_company(db_session):
    recruiter = User(
        username="tailoring_recruiter",
        name="Tailoring Recruiter",
        email="tailoring_recruiter@example.com",
        password_hash="test_hash_only",
        role=UserRole.RECRUITER,
        is_active=True,
    )

    db_session.add(recruiter)
    db_session.flush()

    company = Company(
        name="CareerFlow Test Company",
        industry="Technology",
    )

    db_session.add(company)
    db_session.flush()

    return recruiter, company


@pytest.fixture
def published_job(db_session, recruiter_and_company):
    recruiter, company = recruiter_and_company

    job = Job(
        company_id=company.id,
        posted_by_user_id=recruiter.id,
        title="Python Backend Developer",
        description="Develop backend APIs using Python.",
        responsibilities="Build and maintain REST APIs.",
        required_skills="Python, SQL, FastAPI, Docker",
        employment_type=EmploymentType.FULL_TIME,
        work_arrangement=WorkArrangement.REMOTE,
        experience_min_years=0,
        experience_max_years=2,
        status=JobStatus.PUBLISHED,
    )

    db_session.add(job)
    db_session.flush()

    return job


@pytest.fixture
def candidate_resume(db_session, test_candidate, analysis_data):
    profile = db_session.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == test_candidate.id
        )
    )

    assert profile is not None

    resume = Resume(
        candidate_profile_id=profile.id,
        original_filename="tailoring_resume.pdf",
        file_path="test/tailoring_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(resume)
    db_session.flush()

    analysis = ResumeAnalysis(
        resume_id=resume.id,
        analysis_version=1,
        analysis_data=analysis_data,
        model_name="test-analysis-model",
    )

    db_session.add(analysis)
    db_session.flush()

    return resume, analysis


# ---------------------------------------------------------
# TEST CLIENT
# ---------------------------------------------------------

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


# =========================================================
# 1. AI SERVICE TESTS
# =========================================================

@pytest.mark.asyncio
async def test_ai_tailoring_success(
    analysis_data,
    job_data,
    valid_result,
):
    with patch(
        "app.services.ai.resume_tailoring_ai.generate_response",
        new_callable=AsyncMock,
        return_value=json.dumps(valid_result),
    ):
        result = await generate_resume_tailoring_suggestions(
            client=AsyncMock(),
            analysis_data=analysis_data,
            job_data=job_data,
        )

    assert isinstance(result, ResumeTailoringResult)
    assert "Python" in result.matching_skills
    assert "Docker" in result.skills_not_evidenced


@pytest.mark.asyncio
async def test_ai_rejects_empty_analysis(job_data):
    with pytest.raises(ValueError):
        await generate_resume_tailoring_suggestions(
            client=AsyncMock(),
            analysis_data={},
            job_data=job_data,
        )


@pytest.mark.asyncio
async def test_ai_rejects_empty_job(analysis_data):
    with pytest.raises(ValueError):
        await generate_resume_tailoring_suggestions(
            client=AsyncMock(),
            analysis_data=analysis_data,
            job_data={},
        )


@pytest.mark.asyncio
async def test_ai_rejects_missing_job_title(analysis_data):
    with pytest.raises(ValueError):
        await generate_resume_tailoring_suggestions(
            client=AsyncMock(),
            analysis_data=analysis_data,
            job_data={"description": "Backend developer"},
        )


@pytest.mark.asyncio
async def test_ai_invalid_json(analysis_data, job_data):
    with patch(
        "app.services.ai.resume_tailoring_ai.generate_response",
        new_callable=AsyncMock,
        return_value="Invalid JSON",
    ):
        with pytest.raises(ValueError):
            await generate_resume_tailoring_suggestions(
                client=AsyncMock(),
                analysis_data=analysis_data,
                job_data=job_data,
            )


@pytest.mark.asyncio
async def test_ai_invalid_schema(
    analysis_data,
    job_data,
):
    invalid_response = {
        "overall_alignment_summary": "Too short",
        "unexpected_field": "invalid",
    }

    with patch(
        "app.services.ai.resume_tailoring_ai.generate_response",
        new_callable=AsyncMock,
        return_value=json.dumps(invalid_response),
    ):
        with pytest.raises(ValueError):
            await generate_resume_tailoring_suggestions(
                client=AsyncMock(),
                analysis_data=analysis_data,
                job_data=job_data,
            )


@pytest.mark.asyncio
async def test_ai_groq_failure(analysis_data, job_data):
    with patch(
        "app.services.ai.resume_tailoring_ai.generate_response",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Groq unavailable"),
    ):
        with pytest.raises(RuntimeError):
            await generate_resume_tailoring_suggestions(
                client=AsyncMock(),
                analysis_data=analysis_data,
                job_data=job_data,
            )


# =========================================================
# 2. DATABASE SERVICE TESTS
# =========================================================

def test_save_tailoring_result(
    db_session,
    candidate_resume,
    published_job,
    tailoring_result,
):
    resume, analysis = candidate_resume

    record = save_resume_tailoring(
        db=db_session,
        resume_id=resume.id,
        job_id=published_job.id,
        analysis_id=analysis.id,
        tailoring_result=tailoring_result,
        model_name="test-model",
    )

    assert isinstance(record, ResumeTailoring)
    assert record.resume_id == resume.id
    assert record.job_id == published_job.id
    assert record.analysis_id == analysis.id
    assert record.model_name == "test-model"
    assert record.tailoring_result["matching_skills"] == [
        "Python",
        "SQL",
        "FastAPI",
    ]


def test_get_tailoring_history(
    db_session,
    candidate_resume,
    published_job,
    tailoring_result,
):
    resume, analysis = candidate_resume

    save_resume_tailoring(
        db=db_session,
        resume_id=resume.id,
        job_id=published_job.id,
        analysis_id=analysis.id,
        tailoring_result=tailoring_result,
        model_name="test-model",
    )

    db_session.flush()

    history = get_resume_tailoring_history(
        db=db_session,
        resume_id=resume.id,
        page=1,
        page_size=10,
    )

    assert len(history) == 1
    assert history[0].resume_id == resume.id
    assert history[0].job_id == published_job.id


@pytest.mark.parametrize(
    "page,page_size",
    [
        (0, 10),
        (-1, 10),
        (1, 0),
        (1, 101),
    ],
)
def test_invalid_history_pagination(
    db_session,
    page,
    page_size,
):
    with pytest.raises(ValueError):
        get_resume_tailoring_history(
            db=db_session,
            resume_id=1,
            page=page,
            page_size=page_size,
        )


# =========================================================
# 3. API ENDPOINT TESTS
# =========================================================

def test_tailoring_endpoint_success(
    client,
    candidate_resume,
    published_job,
    tailoring_result,
):
    resume, analysis = candidate_resume
    client.app.state.groq_client = object()

    with patch(
        "app.routers.resumes.generate_resume_tailoring_suggestions",
        new_callable=AsyncMock,
        return_value=tailoring_result,
    ):
        response = client.post(
            f"/resumes/{resume.id}/tailor/{published_job.id}"
        )

    assert response.status_code == 201

    data = response.json()

    assert data["resume_id"] == resume.id
    assert data["job_id"] == published_job.id
    assert data["analysis_id"] == analysis.id
    assert data["tailoring_result"]["matching_skills"] == [
        "Python",
        "SQL",
        "FastAPI",
    ]
    assert data["model_name"]


def test_tailoring_history_endpoint_success(
    client,
    db_session,
    candidate_resume,
    published_job,
    tailoring_result,
):
    resume, analysis = candidate_resume

    save_resume_tailoring(
        db=db_session,
        resume_id=resume.id,
        job_id=published_job.id,
        analysis_id=analysis.id,
        tailoring_result=tailoring_result,
        model_name="test-model",
    )

    db_session.flush()

    response = client.get(
        f"/resumes/{resume.id}/tailoring-history"
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["resume_id"] == resume.id
    assert data[0]["job_id"] == published_job.id
    assert data[0]["analysis_id"] == analysis.id


def test_tailoring_resume_not_found(
    client,
    published_job,
):
    response = client.post(
        f"/resumes/999999/tailor/{published_job.id}"
    )

    assert response.status_code == 404


def test_tailoring_job_not_found(
    client,
    candidate_resume,
):
    resume, _ = candidate_resume

    response = client.post(
        f"/resumes/{resume.id}/tailor/999999"
    )

    assert response.status_code == 404


def test_tailoring_unpublished_job(
    client,
    db_session,
    candidate_resume,
    published_job,
):
    resume, _ = candidate_resume

    published_job.status = JobStatus.DRAFT
    db_session.flush()

    response = client.post(
        f"/resumes/{resume.id}/tailor/{published_job.id}"
    )

    assert response.status_code in (400, 404)


def test_tailoring_without_analysis(
    client,
    db_session,
    candidate_resume,
    published_job,
):
    resume, analysis = candidate_resume

    db_session.delete(analysis)
    db_session.flush()

    response = client.post(
        f"/resumes/{resume.id}/tailor/{published_job.id}"
    )

    assert response.status_code == 409


def test_tailoring_without_groq(
    client,
    candidate_resume,
    published_job,
):
    resume, _ = candidate_resume
    client.app.state.groq_client = None

    response = client.post(
        f"/resumes/{resume.id}/tailor/{published_job.id}"
    )

    assert response.status_code == 503


def test_tailoring_ai_failure(
    client,
    candidate_resume,
    published_job,
):
    resume, _ = candidate_resume
    client.app.state.groq_client = object()

    with patch(
        "app.routers.resumes.generate_resume_tailoring_suggestions",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Groq unavailable"),
    ):
        response = client.post(
            f"/resumes/{resume.id}/tailor/{published_job.id}"
        )

    assert response.status_code == 502


def test_candidate_cannot_tailor_another_candidates_resume(
    client,
    db_session,
    published_job,
):
    other_user = User(
        username="another_candidate",
        name="Another Candidate",
        email="another_candidate@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(other_user)
    db_session.flush()

    other_profile = CandidateProfile(
        user_id=other_user.id,
    )

    db_session.add(other_profile)
    db_session.flush()

    other_resume = Resume(
        candidate_profile_id=other_profile.id,
        original_filename="other_resume.pdf",
        file_path="test/other_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(other_resume)
    db_session.flush()

    response = client.post(
        f"/resumes/{other_resume.id}/tailor/{published_job.id}"
    )

    assert response.status_code in (403, 404)


def test_candidate_cannot_view_another_candidates_history(
    client,
    db_session,
):
    other_user = User(
        username="another_history_candidate",
        name="Another History Candidate",
        email="another_history_candidate@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(other_user)
    db_session.flush()

    other_profile = CandidateProfile(
        user_id=other_user.id,
    )

    db_session.add(other_profile)
    db_session.flush()

    other_resume = Resume(
        candidate_profile_id=other_profile.id,
        original_filename="other_history.pdf",
        file_path="test/other_history.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(other_resume)
    db_session.flush()

    response = client.get(
        f"/resumes/{other_resume.id}/tailoring-history"
    )

    assert response.status_code in (403, 404)
