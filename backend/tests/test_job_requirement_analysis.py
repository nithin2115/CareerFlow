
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
from app.models.recruiter_company import (
    RecruiterCompany,
    CompanyMembershipRole,
    MembershipStatus,
)
from app.models.job_requirement_analysis import JobRequirementAnalysis

from app.schemas.job_requirement_analysis import JobRequirementResult

from app.services.ai.job_requirement_ai import analyze_job_requirements
from app.services.ai.job_requirement_service_DB import (
    save_job_requirement_analysis,
    get_latest_job_requirement_analysis,
    get_job_requirement_analysis_history,
)


# =========================================================
# LIFESPAN
# =========================================================

@asynccontextmanager
async def lifespan_override(app):
    app.state.groq_client = None
    yield


# =========================================================
# TEST DATA
# =========================================================

@pytest.fixture
def job_data():
    return {
        "title": "Python Backend Developer",
        "description": (
            "We are looking for a Python backend developer "
            "with experience in REST APIs and databases."
        ),
        "responsibilities": (
            "Develop APIs, maintain backend services, "
            "write tests and optimize database queries."
        ),
        "required_skills": "Python, SQL, FastAPI, PostgreSQL",
        "experience_min_years": 0,
        "experience_max_years": 2,
    }


@pytest.fixture
def valid_result():
    return {
        "job_title": "Python Backend Developer",
        "role_summary": (
            "Entry-level backend developer responsible "
            "for developing and maintaining APIs."
        ),
        "required_skills": [
            {
                "name": "Python",
                "category": "programming",
                "importance": "must_have",
                "reason": "Core backend programming language.",
            },
            {
                "name": "SQL",
                "category": "database",
                "importance": "must_have",
                "reason": "Required for database operations.",
            },
        ],
        "preferred_skills": [
            {
                "name": "Docker",
                "category": "devops",
                "importance": "good_to_have",
                "reason": "Useful for application deployment.",
            }
        ],
        "experience": {
            "minimum_years": 0,
            "maximum_years": 2,
            "relevant_experience": [
                "Backend development",
                "REST API development",
            ],
            "entry_level": True,
        },
        "education_requirements": [
            {
                "qualification": "Bachelor's degree",
                "field_of_study": "Computer Science",
                "importance": "preferred",
                "reason": "Relevant academic background.",
            }
        ],
        "responsibilities": [
            "Develop REST APIs",
            "Maintain backend services",
            "Optimize database queries",
        ],
        "must_have_criteria": [
            "Python programming",
            "SQL knowledge",
        ],
        "good_to_have_criteria": [
            "Docker knowledge",
        ],
        "technical_keywords": [
            "Python",
            "SQL",
            "FastAPI",
            "PostgreSQL",
            "REST API",
        ],
        "domain_keywords": [
            "Backend Development",
            "Software Engineering",
        ],
    }


@pytest.fixture
def requirement_result(valid_result):
    return JobRequirementResult.model_validate(valid_result)


# =========================================================
# USER, COMPANY AND JOB FIXTURES
# =========================================================

@pytest.fixture
def recruiter_and_company(db_session):
    recruiter = User(
        username="requirement_recruiter",
        name="Requirement Recruiter",
        email="requirement_recruiter@example.com",
        password_hash="test_hash_only",
        role=UserRole.RECRUITER,
        is_active=True,
    )

    db_session.add(recruiter)
    db_session.flush()

    company = Company(
        name="CareerFlow Requirement Test Company",
        industry="Technology",
    )

    db_session.add(company)
    db_session.flush()

    membership = RecruiterCompany(
        user_id=recruiter.id,
        company_id=company.id,
        role=CompanyMembershipRole.RECRUITER,
        status=MembershipStatus.ACTIVE,
    )

    db_session.add(membership)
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
        required_skills="Python, SQL, FastAPI, PostgreSQL",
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
def viewer_user(db_session, recruiter_and_company):
    _, company = recruiter_and_company

    viewer = User(
        username="requirement_viewer",
        name="Requirement Viewer",
        email="requirement_viewer@example.com",
        password_hash="test_hash_only",
        role=UserRole.RECRUITER,
        is_active=True,
    )

    db_session.add(viewer)
    db_session.flush()

    membership = RecruiterCompany(
        user_id=viewer.id,
        company_id=company.id,
        role=CompanyMembershipRole.VIEWER,
        status=MembershipStatus.ACTIVE,
    )

    db_session.add(membership)
    db_session.flush()

    return viewer


@pytest.fixture
def candidate_user(db_session):
    candidate = User(
        username="requirement_candidate",
        name="Requirement Candidate",
        email="requirement_candidate@example.com",
        password_hash="test_hash_only",
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(candidate)
    db_session.flush()

    return candidate


# =========================================================
# API CLIENT
# =========================================================

@pytest.fixture
def api_client(db_session):
    def make_client(user):
        def override_get_db():
            yield db_session

        def override_get_current_user():
            return user

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_user] = (
            override_get_current_user
        )

        app.router.lifespan_context = lifespan_override

        return TestClient(
            app,
            raise_server_exceptions=False,
        )

    clients = []

    def factory(user):
        client = make_client(user)
        clients.append(client)
        return client

    yield factory

    for client in clients:
        client.close()

    app.dependency_overrides.clear()
    app.state.groq_client = None


# =========================================================
# 1. AI SERVICE TESTS
# =========================================================

@pytest.mark.asyncio
async def test_ai_requirement_analysis_success(
    job_data,
    valid_result,
):
    with patch(
        "app.services.ai.job_requirement_ai.generate_response",
        new_callable=AsyncMock,
        return_value=json.dumps(valid_result),
    ):
        result = await analyze_job_requirements(
            client=AsyncMock(),
            job_data=job_data,
        )

    assert isinstance(result, JobRequirementResult)
    assert result.job_title == "Python Backend Developer"
    assert len(result.required_skills) == 2
    assert result.required_skills[0].name == "Python"


@pytest.mark.asyncio
async def test_ai_rejects_empty_job():
    with pytest.raises(ValueError):
        await analyze_job_requirements(
            client=AsyncMock(),
            job_data={},
        )


@pytest.mark.asyncio
async def test_ai_rejects_missing_job_title():
    with pytest.raises(ValueError):
        await analyze_job_requirements(
            client=AsyncMock(),
            job_data={
                "description": "Backend developer position"
            },
        )


@pytest.mark.asyncio
async def test_ai_rejects_invalid_json(job_data):
    with patch(
        "app.services.ai.job_requirement_ai.generate_response",
        new_callable=AsyncMock,
        return_value="Invalid JSON response",
    ):
        with pytest.raises(ValueError):
            await analyze_job_requirements(
                client=AsyncMock(),
                job_data=job_data,
            )


@pytest.mark.asyncio
async def test_ai_rejects_invalid_schema(job_data):
    invalid_result = {
        "job_title": "Python Developer",
        "required_skills": [
            {
                "name": "Python",
                "category": "programming",
                "importance": "invalid_value",
                "reason": "Required skill.",
            }
        ],
    }

    with patch(
        "app.services.ai.job_requirement_ai.generate_response",
        new_callable=AsyncMock,
        return_value=json.dumps(invalid_result),
    ):
        with pytest.raises(ValueError):
            await analyze_job_requirements(
                client=AsyncMock(),
                job_data=job_data,
            )


@pytest.mark.asyncio
async def test_ai_groq_failure(job_data):
    with patch(
        "app.services.ai.job_requirement_ai.generate_response",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Groq unavailable"),
    ):
        with pytest.raises(RuntimeError):
            await analyze_job_requirements(
                client=AsyncMock(),
                job_data=job_data,
            )


@pytest.mark.asyncio
async def test_ai_uses_database_experience_values(
    job_data,
    valid_result,
):
    job_data["experience_min_years"] = 1
    job_data["experience_max_years"] = 3

    with patch(
        "app.services.ai.job_requirement_ai.generate_response",
        new_callable=AsyncMock,
        return_value=json.dumps(valid_result),
    ):
        result = await analyze_job_requirements(
            client=AsyncMock(),
            job_data=job_data,
        )

    assert result.experience.minimum_years == 1
    assert result.experience.maximum_years == 3


# =========================================================
# 2. DATABASE SERVICE TESTS
# =========================================================

def test_save_requirement_analysis(
    db_session,
    published_job,
    requirement_result,
):
    record = save_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
        source_hash="a" * 64,
        requirement_data=requirement_result,
        model_name="test-model",
    )

    assert isinstance(record, JobRequirementAnalysis)
    assert record.job_id == published_job.id
    assert record.analysis_version == 1
    assert record.source_hash == "a" * 64
    assert record.model_name == "test-model"


def test_get_latest_requirement_analysis(
    db_session,
    published_job,
    requirement_result,
):
    saved = save_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
        source_hash="a" * 64,
        requirement_data=requirement_result,
        model_name="test-model",
    )

    latest = get_latest_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
    )

    assert latest is not None
    assert latest.id == saved.id
    assert latest.analysis_version == 1


def test_requirement_analysis_versioning(
    db_session,
    published_job,
    requirement_result,
):
    first = save_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
        source_hash="a" * 64,
        requirement_data=requirement_result,
        model_name="test-model",
    )

    second = save_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
        source_hash="b" * 64,
        requirement_data=requirement_result,
        model_name="test-model",
    )

    assert first.analysis_version == 1
    assert second.analysis_version == 2


def test_get_requirement_analysis_history(
    db_session,
    published_job,
    requirement_result,
):
    save_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
        source_hash="a" * 64,
        requirement_data=requirement_result,
        model_name="test-model",
    )

    save_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
        source_hash="b" * 64,
        requirement_data=requirement_result,
        model_name="test-model",
    )

    history = get_job_requirement_analysis_history(
        db=db_session,
        job_id=published_job.id,
        page=1,
        page_size=10,
    )

    assert len(history) == 2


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
        get_job_requirement_analysis_history(
            db=db_session,
            job_id=1,
            page=page,
            page_size=page_size,
        )


# =========================================================
# 3. API ENDPOINT TESTS
# =========================================================

def test_analyze_requirements_success(
    api_client,
    recruiter_and_company,
    published_job,
    requirement_result,
):
    recruiter, _ = recruiter_and_company
    client = api_client(recruiter)

    client.app.state.groq_client = object()

    with patch(
        "app.routers.jobs.analyze_job_requirements",
        new_callable=AsyncMock,
        return_value=requirement_result,
    ) as ai_mock:
        response = client.post(
            f"/jobs/{published_job.id}/analyze-requirements"
        )

    assert response.status_code == 201

    data = response.json()

    assert data["job_id"] == published_job.id
    assert data["analysis_version"] == 1
    assert data["requirement_data"]["job_title"] == (
        "Python Backend Developer"
    )
    assert len(data["source_hash"]) == 64

    ai_mock.assert_awaited_once()


def test_analyze_requirements_job_not_found(
    api_client,
    recruiter_and_company,
):
    recruiter, _ = recruiter_and_company
    client = api_client(recruiter)

    response = client.post(
        "/jobs/999999/analyze-requirements"
    )

    assert response.status_code == 404


def test_analyze_requirements_without_groq(
    api_client,
    recruiter_and_company,
    published_job,
):
    recruiter, _ = recruiter_and_company
    client = api_client(recruiter)

    client.app.state.groq_client = None

    response = client.post(
        f"/jobs/{published_job.id}/analyze-requirements"
    )

    assert response.status_code == 503


def test_analyze_requirements_ai_failure(
    api_client,
    recruiter_and_company,
    published_job,
):
    recruiter, _ = recruiter_and_company
    client = api_client(recruiter)

    client.app.state.groq_client = object()

    with patch(
        "app.routers.jobs.analyze_job_requirements",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Groq unavailable"),
    ):
        response = client.post(
            f"/jobs/{published_job.id}/analyze-requirements"
        )

    assert response.status_code == 502


def test_analyze_requirements_invalid_ai_result(
    api_client,
    recruiter_and_company,
    published_job,
):
    recruiter, _ = recruiter_and_company
    client = api_client(recruiter)

    client.app.state.groq_client = object()

    with patch(
        "app.routers.jobs.analyze_job_requirements",
        new_callable=AsyncMock,
        side_effect=ValueError("Invalid AI response"),
    ):
        response = client.post(
            f"/jobs/{published_job.id}/analyze-requirements"
        )

    assert response.status_code == 502


def test_analyze_requirements_cache_hit(
    api_client,
    recruiter_and_company,
    published_job,
    requirement_result,
):
    recruiter, _ = recruiter_and_company
    client = api_client(recruiter)

    client.app.state.groq_client = object()

    with patch(
        "app.routers.jobs.analyze_job_requirements",
        new_callable=AsyncMock,
        return_value=requirement_result,
    ) as ai_mock:
        first_response = client.post(
            f"/jobs/{published_job.id}/analyze-requirements"
        )

        second_response = client.post(
            f"/jobs/{published_job.id}/analyze-requirements"
        )

    assert first_response.status_code == 201
    assert second_response.status_code == 201

    assert (
        first_response.json()["id"]
        == second_response.json()["id"]
    )

    # Groq should only be called for the first request.
    ai_mock.assert_awaited_once()


def test_analyze_requirements_reanalyzes_changed_job(
    api_client,
    db_session,
    recruiter_and_company,
    published_job,
    requirement_result,
):
    recruiter, _ = recruiter_and_company
    client = api_client(recruiter)

    client.app.state.groq_client = object()

    with patch(
        "app.routers.jobs.analyze_job_requirements",
        new_callable=AsyncMock,
        return_value=requirement_result,
    ) as ai_mock:
        first_response = client.post(
            f"/jobs/{published_job.id}/analyze-requirements"
        )

        published_job.description = (
            "Updated job description with additional requirements."
        )
        db_session.flush()

        second_response = client.post(
            f"/jobs/{published_job.id}/analyze-requirements"
        )

    assert first_response.status_code == 201
    assert second_response.status_code == 201

    assert (
        second_response.json()["analysis_version"] == 2
    )

    assert ai_mock.await_count == 2


def test_get_requirement_analysis_success(
    api_client,
    db_session,
    recruiter_and_company,
    published_job,
    requirement_result,
):
    recruiter, _ = recruiter_and_company

    save_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
        source_hash="a" * 64,
        requirement_data=requirement_result,
        model_name="test-model",
    )

    db_session.flush()

    client = api_client(recruiter)

    response = client.get(
        f"/jobs/{published_job.id}/requirement-analysis"
    )

    assert response.status_code == 200
    assert response.json()["job_id"] == published_job.id


def test_get_requirement_analysis_not_found(
    api_client,
    recruiter_and_company,
    published_job,
):
    recruiter, _ = recruiter_and_company
    client = api_client(recruiter)

    response = client.get(
        f"/jobs/{published_job.id}/requirement-analysis"
    )

    assert response.status_code == 404


def test_get_requirement_analysis_history_success(
    api_client,
    db_session,
    recruiter_and_company,
    published_job,
    requirement_result,
):
    recruiter, _ = recruiter_and_company

    save_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
        source_hash="a" * 64,
        requirement_data=requirement_result,
        model_name="test-model",
    )

    save_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
        source_hash="b" * 64,
        requirement_data=requirement_result,
        model_name="test-model",
    )

    db_session.flush()

    client = api_client(recruiter)

    response = client.get(
        f"/jobs/{published_job.id}/requirement-analysis/history"
    )

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_requirement_history_pagination_validation(
    api_client,
    recruiter_and_company,
    published_job,
):
    recruiter, _ = recruiter_and_company
    client = api_client(recruiter)

    response = client.get(
        f"/jobs/{published_job.id}/requirement-analysis/history"
        "?page=0&page_size=10"
    )

    assert response.status_code == 422


# =========================================================
# 4. AUTHORIZATION TESTS
# =========================================================

def test_candidate_cannot_analyze_job(
    api_client,
    candidate_user,
    published_job,
):
    client = api_client(candidate_user)

    response = client.post(
        f"/jobs/{published_job.id}/analyze-requirements"
    )

    assert response.status_code == 403


def test_viewer_cannot_analyze_job(
    api_client,
    viewer_user,
    published_job,
):
    client = api_client(viewer_user)

    response = client.post(
        f"/jobs/{published_job.id}/analyze-requirements"
    )

    assert response.status_code == 403


def test_viewer_can_view_requirement_analysis(
    api_client,
    db_session,
    viewer_user,
    published_job,
    requirement_result,
):
    save_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
        source_hash="a" * 64,
        requirement_data=requirement_result,
        model_name="test-model",
    )

    db_session.flush()

    client = api_client(viewer_user)

    response = client.get(
        f"/jobs/{published_job.id}/requirement-analysis"
    )

    assert response.status_code == 200


def test_viewer_can_view_requirement_history(
    api_client,
    db_session,
    viewer_user,
    published_job,
    requirement_result,
):
    save_job_requirement_analysis(
        db=db_session,
        job_id=published_job.id,
        source_hash="a" * 64,
        requirement_data=requirement_result,
        model_name="test-model",
    )

    db_session.flush()

    client = api_client(viewer_user)

    response = client.get(
        f"/jobs/{published_job.id}/requirement-analysis/history"
    )

    assert response.status_code == 200


def test_recruiter_without_company_membership_denied(
    api_client,
    db_session,
    published_job,
):
    outsider = User(
        username="outsider_recruiter",
        name="Outsider Recruiter",
        email="outsider_recruiter@example.com",
        password_hash="test_hash_only",
        role=UserRole.RECRUITER,
        is_active=True,
    )

    db_session.add(outsider)
    db_session.flush()

    client = api_client(outsider)

    response = client.post(
        f"/jobs/{published_job.id}/analyze-requirements"
    )

    assert response.status_code == 403
