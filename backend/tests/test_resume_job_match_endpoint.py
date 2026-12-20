import json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch
from app.services.ai.resume_job_semantic_match import (
    SemanticMatchItem,
)
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.core.auth import get_current_user
from app.core.database import get_db

from app.models.user import User, UserRole
from app.models.company import Company
from app.models.jobs import Job, JobStatus, EmploymentType, WorkArrangement
from app.models.candidate_profile import CandidateProfile
from app.models.resume import Resume
from app.models.resume_analysis import ResumeAnalysis
from app.models.job_requirement_analysis import JobRequirementAnalysis
from app.models.resume_job_match import ResumeJobMatch

from app.schemas.resume_job_match import (
    ResumeJobMatchAIExplanation,
)

from app.services.ai.resume_job_match_engine import (
    calculate_resume_job_match,
)
from app.services.ai.resume_job_match_ai import (
    generate_resume_job_match_explanation,
)
from app.services.ai.resume_job_match_service_DB import (
    save_resume_job_match,
    get_resume_job_match_by_id,
    get_latest_resume_job_match,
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
        "contact": {
            "name": "Test Candidate",
            "email": "candidate@example.com",
        },
        "professional_summary": "Python backend developer.",
        "skills": [
            {
                "name": "Python",
                "category": "Programming",
                "evidence": "Used in backend projects.",
            },
            {
                "name": "SQL",
                "category": "Database",
                "evidence": "Used in database projects.",
            },
            {
                "name": "FastAPI",
                "category": "Framework",
                "evidence": "Built REST APIs.",
            },
        ],
        "work_experience": [],
        "education": [
            {
                "institution": "Test University",
                "degree": "B.Tech",
                "field_of_study": "Computer Science",
                "start_date": "2021",
                "end_date": "2025",
                "grade": "9.0",
            }
        ],
        "projects": [
            {
                "name": "CareerFlow",
                "description": "A career platform.",
                "technologies": ["Python", "FastAPI", "PostgreSQL"],
            }
        ],
        "certifications": [],
    }


@pytest.fixture
def requirement_data():
    return {
        "job_title": "Python Backend Developer",
        "role_summary": "Develop backend applications.",
        "required_skills": [
            {
                "name": "Python",
                "category": "Programming",
                "importance": "must_have",
                "reason": "Core language.",
            },
            {
                "name": "SQL",
                "category": "Database",
                "importance": "must_have",
                "reason": "Database operations.",
            },
            {
                "name": "Docker",
                "category": "DevOps",
                "importance": "must_have",
                "reason": "Containerization.",
            },
        ],
        "preferred_skills": [
            {
                "name": "FastAPI",
                "category": "Framework",
                "importance": "good_to_have",
                "reason": "Backend framework.",
            }
        ],
        "experience": {
            "minimum_years": 0,
            "maximum_years": 2,
            "relevant_experience": ["Backend development"],
            "entry_level": True,
        },
        "education_requirements": [
            {
                "qualification": "B.Tech",
                "field_of_study": "Computer Science",
                "importance": "required",
                "reason": "Relevant degree.",
            }
        ],
        "responsibilities": [
            "Build REST APIs.",
            "Maintain backend services.",
        ],
        "must_have_criteria": ["Python programming"],
        "good_to_have_criteria": ["FastAPI experience"],
        "technical_keywords": ["Python", "SQL", "Docker"],
        "domain_keywords": ["Backend development"],
    }


@pytest.fixture
def valid_ai_explanation():
    return {
        "summary": (
            "Your resume demonstrates relevant Python and SQL "
            "skills for this backend role."
        ),
        "strengths": [
            "Python skill is evidenced in your resume.",
            "Your education is relevant to the role.",
        ],
        "improvement_areas": [
            "Docker is not evidenced in your resume.",
        ],
        "recommendations": [
            "Add Docker experience if you have genuinely used it.",
        ],
    }


# ---------------------------------------------------------
# CANDIDATE AND JOB FIXTURES
# ---------------------------------------------------------

@pytest.fixture
def test_candidate(db_session):
    user = User(
        username="match_candidate",
        name="Match Candidate",
        email="match_candidate@example.com",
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
        username="match_recruiter",
        name="Match Recruiter",
        email="match_recruiter@example.com",
        password_hash="test_hash_only",
        role=UserRole.RECRUITER,
        is_active=True,
    )

    db_session.add(recruiter)
    db_session.flush()

    company = Company(
        name="CareerFlow Match Test Company",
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
        required_skills="Python, SQL, Docker",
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
        original_filename="match_resume.pdf",
        file_path="test/match_resume.pdf",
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


@pytest.fixture
def job_requirement_record(
    db_session,
    published_job,
    requirement_data,
):
    record = JobRequirementAnalysis(
        job_id=published_job.id,
        analysis_version=1,
        source_hash="test-source-hash",
        requirement_data=requirement_data,
        model_name="test-requirement-model",
    )

    db_session.add(record)
    db_session.flush()

    return record


@pytest.fixture
def match_dependencies(
    candidate_resume,
    job_requirement_record,
):
    resume, resume_analysis = candidate_resume

    return resume, resume_analysis, job_requirement_record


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
# 1. MATCHING ENGINE TESTS
# =========================================================

def test_matching_engine_returns_valid_result(
    analysis_data,
    requirement_data,
):
    result = calculate_resume_job_match(
        analysis_data=analysis_data,
        requirement_data=requirement_data,
    )

    assert 0 <= result.overall_match_score <= 100
    assert result.score_breakdown.required_skills_score >= 0
    assert result.matching_required_skills
    assert result.missing_required_skills

    matching_names = [
        item.name for item in result.matching_required_skills
    ]
    missing_names = [
        item.name for item in result.missing_required_skills
    ]

    assert "Python" in matching_names
    assert "Docker" in missing_names


def test_matching_engine_does_not_invent_resume_skills(
    requirement_data,
):
    minimal_analysis = {
        "skills": [
            {
                "name": "Python",
                "category": "Programming",
                "evidence": "Python project.",
            }
        ],
        "work_experience": [],
        "education": [],
        "projects": [],
        "certifications": [],
    }

    result = calculate_resume_job_match(
        analysis_data=minimal_analysis,
        requirement_data=requirement_data,
    )

    matching_names = {
        item.name for item in result.matching_required_skills
    }

    assert matching_names == {"Python"}


def test_matching_engine_handles_empty_requirements(
    analysis_data,
):
    empty_requirements = {
        "required_skills": [],
        "preferred_skills": [],
        "experience": {},
        "education_requirements": [],
    }

    result = calculate_resume_job_match(
        analysis_data=analysis_data,
        requirement_data=empty_requirements,
    )

    assert 0 <= result.overall_match_score <= 100


# =========================================================
# 2. AI EXPLANATION SERVICE TESTS
# =========================================================

@pytest.mark.asyncio
async def test_ai_match_explanation_success(
    analysis_data,
    requirement_data,
    valid_ai_explanation,
):
    match_result = calculate_resume_job_match(
        analysis_data=analysis_data,
        requirement_data=requirement_data,
    ).model_dump(mode="json")

    with patch(
        "app.services.ai.resume_job_match_ai.generate_response",
        new_callable=AsyncMock,
        return_value=json.dumps(valid_ai_explanation),
    ):
        result = await generate_resume_job_match_explanation(
            client=AsyncMock(),
            match_result=match_result,
        )

    assert isinstance(result, ResumeJobMatchAIExplanation)
    assert result.summary
    assert result.recommendations


@pytest.mark.asyncio
async def test_ai_match_explanation_rejects_invalid_json():
    with patch(
        "app.services.ai.resume_job_match_ai.generate_response",
        new_callable=AsyncMock,
        return_value="Invalid JSON",
    ):
        with pytest.raises(ValueError):
            await generate_resume_job_match_explanation(
                client=AsyncMock(),
                match_result={"overall_match_score": 70},
            )


@pytest.mark.asyncio
async def test_ai_match_explanation_handles_groq_failure():
    with patch(
        "app.services.ai.resume_job_match_ai.generate_response",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Groq unavailable"),
    ):
        with pytest.raises(RuntimeError):
            await generate_resume_job_match_explanation(
                client=AsyncMock(),
                match_result={"overall_match_score": 70},
            )


# =========================================================
# 3. DATABASE SERVICE TESTS
# =========================================================

def test_save_resume_job_match(
    db_session,
    match_dependencies,
    analysis_data,
    requirement_data,
):
    resume, analysis, requirement_record = match_dependencies

    result = calculate_resume_job_match(
        analysis_data=analysis_data,
        requirement_data=requirement_data,
    ).model_dump(mode="json")

    record = save_resume_job_match(
        db=db_session,
        resume_id=resume.id,
        job_id=requirement_record.job_id,
        analysis_id=analysis.id,
        job_requirement_analysis_id=requirement_record.id,
        match_result=result,
        ai_explanation=None,
        ai_explanation_status="skipped",
        model_name=None,
    )

    assert isinstance(record, ResumeJobMatch)
    assert record.resume_id == resume.id
    assert record.job_id == requirement_record.job_id
    assert record.analysis_id == analysis.id
    assert (
        record.job_requirement_analysis_id
        == requirement_record.id
    )
    assert record.ai_explanation_status == "skipped"


def test_get_resume_job_match_by_id(
    db_session,
    match_dependencies,
    analysis_data,
    requirement_data,
):
    resume, analysis, requirement_record = match_dependencies

    result = calculate_resume_job_match(
        analysis_data=analysis_data,
        requirement_data=requirement_data,
    ).model_dump(mode="json")

    record = save_resume_job_match(
        db=db_session,
        resume_id=resume.id,
        job_id=requirement_record.job_id,
        analysis_id=analysis.id,
        job_requirement_analysis_id=requirement_record.id,
        match_result=result,
        ai_explanation_status="skipped",
    )

    db_session.flush()

    fetched = get_resume_job_match_by_id(
        db=db_session,
        match_id=record.id,
        resume_id=resume.id,
    )

    assert fetched is not None
    assert fetched.id == record.id


def test_get_latest_resume_job_match(
    db_session,
    match_dependencies,
    analysis_data,
    requirement_data,
):
    resume, analysis, requirement_record = match_dependencies

    result = calculate_resume_job_match(
        analysis_data=analysis_data,
        requirement_data=requirement_data,
    ).model_dump(mode="json")

    record = save_resume_job_match(
        db=db_session,
        resume_id=resume.id,
        job_id=requirement_record.job_id,
        analysis_id=analysis.id,
        job_requirement_analysis_id=requirement_record.id,
        match_result=result,
        ai_explanation_status="skipped",
    )

    db_session.flush()

    latest = get_latest_resume_job_match(
        db=db_session,
        resume_id=resume.id,
        job_id=requirement_record.job_id,
    )

    assert latest is not None
    assert latest.id == record.id


# =========================================================
# 4. API ENDPOINT TESTS
# =========================================================

def test_resume_job_match_endpoint_success_without_groq(
    client,
    match_dependencies,
):
    resume, analysis, requirement_record = match_dependencies
    client.app.state.groq_client = None

    response = client.post(
        f"/resumes/{resume.id}/match/{requirement_record.job_id}"
    )

    assert response.status_code == 201

    data = response.json()

    assert data["resume_id"] == resume.id
    assert data["job_id"] == requirement_record.job_id
    assert data["analysis_id"] == analysis.id
    assert (
        data["job_requirement_analysis_id"]
        == requirement_record.id
    )
    assert 0 <= data["match_result"]["overall_match_score"] <= 100
    assert data["ai_explanation_status"] == "skipped"
    assert data["ai_explanation"] is None
    assert data["match_result"]["semantic_matching"]["status"] == "skipped"
    assert data["match_result"]["semantic_matching"]["matches"] == []
def test_resume_job_match_endpoint_semantic_success(
    client,
    db_session,
    match_dependencies,
    analysis_data,
    requirement_data,
    valid_ai_explanation,
):
    resume, analysis, requirement_record = match_dependencies
    client.app.state.groq_client = object()

    semantic_match = SemanticMatchItem(
        requirement_name="Machine Learning",
        is_matched=True,
        match_type="exact_equivalent",
        evidence_source="skills",
        evidence_quote="Python",
        explanation="Evidence returned by the semantic service.",
    )

    explanation = ResumeJobMatchAIExplanation.model_validate(
        valid_ai_explanation
    )

    with patch(
        "app.routers.resumes.generate_semantic_resume_job_matches",
        new_callable=AsyncMock,
        return_value=[semantic_match],
    ) as mock_semantic, patch(
        "app.routers.resumes.generate_resume_job_match_explanation",
        new_callable=AsyncMock,
        return_value=explanation,
    ):
        response = client.post(
            f"/resumes/{resume.id}/match/{requirement_record.job_id}"
        )

    assert response.status_code == 201

    data = response.json()
    semantic = data["match_result"]["semantic_matching"]

    assert semantic["status"] == "completed"
    assert len(semantic["matches"]) == 1
    assert semantic["matches"][0]["requirement_name"] == "Machine Learning"
    assert semantic["matches"][0]["is_matched"] is True

    mock_semantic.assert_awaited_once()

    # Verify the semantic result was persisted in PostgreSQL JSONB.
    saved_record = db_session.scalar(
        select(ResumeJobMatch).where(
            ResumeJobMatch.id == data["id"]
        )
    )

    assert saved_record is not None
    assert (
        saved_record.match_result["semantic_matching"]["status"]
        == "completed"
    )
    assert len(
        saved_record.match_result["semantic_matching"]["matches"]
    ) == 1

    # Semantic matching must not change the deterministic score.
    expected_result = calculate_resume_job_match(
        analysis_data=analysis_data,
        requirement_data=requirement_data,
    )

    assert (
        data["match_result"]["overall_match_score"]
        == expected_result.overall_match_score
    )
def test_resume_job_match_endpoint_semantic_failure_keeps_score(
    client,
    match_dependencies,
    analysis_data,
    requirement_data,
    valid_ai_explanation,
):
    resume, _, requirement_record = match_dependencies
    client.app.state.groq_client = object()

    explanation = ResumeJobMatchAIExplanation.model_validate(
        valid_ai_explanation
    )

    with patch(
        "app.routers.resumes.generate_semantic_resume_job_matches",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Groq unavailable"),
    ), patch(
        "app.routers.resumes.generate_resume_job_match_explanation",
        new_callable=AsyncMock,
        return_value=explanation,
    ):
        response = client.post(
            f"/resumes/{resume.id}/match/{requirement_record.job_id}"
        )

    assert response.status_code == 201

    data = response.json()

    assert data["match_result"]["semantic_matching"]["status"] == "failed"
    assert data["match_result"]["semantic_matching"]["matches"] == []

    expected_result = calculate_resume_job_match(
        analysis_data=analysis_data,
        requirement_data=requirement_data,
    )

    assert (
        data["match_result"]["overall_match_score"]
        == expected_result.overall_match_score
    )
def test_resume_job_match_endpoint_ai_success(
    client,
    match_dependencies,
    valid_ai_explanation,
):
    resume, analysis, requirement_record = match_dependencies
    client.app.state.groq_client = object()

    explanation = ResumeJobMatchAIExplanation.model_validate(
        valid_ai_explanation
    )

    with patch(
        "app.routers.resumes.generate_resume_job_match_explanation",
        new_callable=AsyncMock,
        return_value=explanation,
    ):
        response = client.post(
            f"/resumes/{resume.id}/match/{requirement_record.job_id}"
        )

    assert response.status_code == 201

    data = response.json()

    assert data["ai_explanation_status"] == "completed"
    assert data["ai_explanation"]["summary"]
    assert data["model_name"]


def test_resume_job_match_endpoint_ai_failure_keeps_score(
    client,
    match_dependencies,
):
    resume, _, requirement_record = match_dependencies
    client.app.state.groq_client = object()

    with patch(
        "app.routers.resumes.generate_resume_job_match_explanation",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Groq unavailable"),
    ):
        response = client.post(
            f"/resumes/{resume.id}/match/{requirement_record.job_id}"
        )

    assert response.status_code == 201

    data = response.json()

    assert data["ai_explanation_status"] == "failed"
    assert data["ai_explanation"] is None
    assert 0 <= data["match_result"]["overall_match_score"] <= 100


def test_resume_job_match_resume_not_found(
    client,
    published_job,
):
    response = client.post(
        f"/resumes/999999/match/{published_job.id}"
    )

    assert response.status_code == 404


def test_resume_job_match_job_not_found(
    client,
    candidate_resume,
):
    resume, _ = candidate_resume

    response = client.post(
        f"/resumes/{resume.id}/match/999999"
    )

    assert response.status_code == 404


def test_resume_job_match_unpublished_job(
    client,
    db_session,
    candidate_resume,
    published_job,
):
    resume, _ = candidate_resume

    published_job.status = JobStatus.DRAFT
    db_session.flush()

    response = client.post(
        f"/resumes/{resume.id}/match/{published_job.id}"
    )

    assert response.status_code == 404


def test_resume_job_match_without_resume_analysis(
    client,
    db_session,
    candidate_resume,
    job_requirement_record,
):
    resume, analysis = candidate_resume

    db_session.delete(analysis)
    db_session.flush()

    response = client.post(
        f"/resumes/{resume.id}/match/{job_requirement_record.job_id}"
    )

    assert response.status_code == 409


def test_resume_job_match_without_job_requirement_analysis(
    client,
    candidate_resume,
    published_job,
):
    resume, _ = candidate_resume

    response = client.post(
        f"/resumes/{resume.id}/match/{published_job.id}"
    )

    assert response.status_code == 409


def test_candidate_cannot_match_another_candidates_resume(
    client,
    db_session,
    published_job,
):
    other_user = User(
        username="another_match_candidate",
        name="Another Match Candidate",
        email="another_match_candidate@example.com",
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
        original_filename="other_match_resume.pdf",
        file_path="test/other_match_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )

    db_session.add(other_resume)
    db_session.flush()

    response = client.post(
        f"/resumes/{other_resume.id}/match/{published_job.id}"
    )

    assert response.status_code in (403, 404)
