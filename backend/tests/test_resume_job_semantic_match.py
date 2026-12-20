
import json
from unittest.mock import AsyncMock, patch

import pytest

from app.services.ai.resume_job_semantic_match import (
    SemanticMatchItem,
    _build_resume_evidence,
    _validate_semantic_match,
    generate_semantic_resume_job_matches,
)


@pytest.fixture
def resume_analysis():
    return {
        "skills": [
            {"name": "ML", "category": "AI"},
            {"name": "Python", "category": "Programming"},
        ],
        "work_experience": [
            {
                "job_title": "Python Developer",
                "responsibilities": [
                    "Developed REST APIs using Python and FastAPI."
                ],
                "technologies": ["FastAPI", "PostgreSQL"],
            }
        ],
        "projects": [
            {
                "name": "CareerFlow",
                "description": "Built an AI-powered recruitment platform.",
                "technologies": ["Python", "FastAPI"],
            }
        ],
        "certifications": [],
        "education": [],
    }


@pytest.fixture
def requirement_data():
    return {
        "required_skills": [
            {"name": "Machine Learning", "category": "AI"},
            {"name": "REST API Development", "category": "Backend"},
        ],
        "preferred_skills": [
            {"name": "PostgreSQL", "category": "Database"},
        ],
    }


def test_build_resume_evidence(resume_analysis):
    evidence = _build_resume_evidence(resume_analysis)

    assert evidence
    assert any(
        item["text"] == "ML"
        for item in evidence
    )


def test_valid_semantic_evidence_is_accepted(resume_analysis):
    evidence = _build_resume_evidence(resume_analysis)

    match = SemanticMatchItem(
        requirement_name="Machine Learning",
        is_matched=True,
        match_type="exact_equivalent",
        evidence_source="skills",
        evidence_quote="ML",
        explanation="ML is an abbreviation for Machine Learning.",
    )

    result = _validate_semantic_match(match, evidence)

    assert result.is_matched is True
    assert result.match_type == "exact_equivalent"


def test_fabricated_evidence_is_rejected(resume_analysis):
    evidence = _build_resume_evidence(resume_analysis)

    match = SemanticMatchItem(
        requirement_name="Java",
        is_matched=True,
        match_type="contextual",
        evidence_source="skills",
        evidence_quote="Java",
        explanation="Candidate has Java experience.",
    )

    result = _validate_semantic_match(match, evidence)

    assert result.is_matched is False
    assert result.evidence_quote is None


def test_missing_evidence_quote_is_rejected(resume_analysis):
    evidence = _build_resume_evidence(resume_analysis)

    match = SemanticMatchItem(
        requirement_name="Machine Learning",
        is_matched=True,
        match_type="contextual",
        evidence_source="skills",
        evidence_quote=None,
        explanation="Possible match.",
    )

    result = _validate_semantic_match(match, evidence)

    assert result.is_matched is False


def test_wrong_evidence_source_is_rejected(resume_analysis):
    evidence = _build_resume_evidence(resume_analysis)

    match = SemanticMatchItem(
        requirement_name="Python",
        is_matched=True,
        match_type="contextual",
        evidence_source="education",
        evidence_quote="Python",
        explanation="Python appears in the resume.",
    )

    result = _validate_semantic_match(match, evidence)

    assert result.is_matched is False


@pytest.mark.asyncio
async def test_generate_semantic_matches_success(
    resume_analysis,
    requirement_data,
):
    ai_response = {
        "matches": [
            {
                "requirement_name": "Machine Learning",
                "is_matched": True,
                "match_type": "exact_equivalent",
                "evidence_source": "skills",
                "evidence_quote": "ML",
                "explanation": "ML is an equivalent abbreviation.",
            },
            {
                "requirement_name": "REST API Development",
                "is_matched": True,
                "match_type": "contextual",
                "evidence_source": "work_experience",
                "evidence_quote": "Developed REST APIs using Python and FastAPI.",
                "explanation": "Resume demonstrates REST API development.",
            },
        ]
    }

    client = object()

    with patch(
        "app.services.ai.resume_job_semantic_match.generate_response",
        new_callable=AsyncMock,
        return_value=json.dumps(ai_response),
    ) as mock_generate:
        results = await generate_semantic_resume_job_matches(
            client,
            resume_analysis,
            requirement_data,
        )

    assert len(results) == 3
    assert results[0].is_matched is True
    assert results[1].is_matched is True

    # PostgreSQL is returned as missing if AI did not return it.
    assert results[2].is_matched is False

    mock_generate.assert_awaited_once()


@pytest.mark.asyncio
async def test_empty_requirements_skip_ai(resume_analysis):
    client = object()

    with patch(
        "app.services.ai.resume_job_semantic_match.generate_response",
        new_callable=AsyncMock,
    ) as mock_generate:
        results = await generate_semantic_resume_job_matches(
            client,
            resume_analysis,
            {
                "required_skills": [],
                "preferred_skills": [],
            },
        )

    assert results == []
    mock_generate.assert_not_awaited()


@pytest.mark.asyncio
async def test_empty_resume_evidence_returns_unmatched_results(
    requirement_data,
):
    client = object()

    with patch(
        "app.services.ai.resume_job_semantic_match.generate_response",
        new_callable=AsyncMock,
    ) as mock_generate:
        results = await generate_semantic_resume_job_matches(
            client,
            {},
            requirement_data,
        )

    assert len(results) == 3
    assert all(not item.is_matched for item in results)
    mock_generate.assert_not_awaited()


@pytest.mark.asyncio
async def test_invalid_ai_json_raises_value_error(
    resume_analysis,
    requirement_data,
):
    with patch(
        "app.services.ai.resume_job_semantic_match.generate_response",
        new_callable=AsyncMock,
        return_value="invalid json",
    ):
        with pytest.raises(ValueError):
            await generate_semantic_resume_job_matches(
                object(),
                resume_analysis,
                requirement_data,
            )


@pytest.mark.asyncio
async def test_ai_provider_failure_propagates(
    resume_analysis,
    requirement_data,
):
    with patch(
        "app.services.ai.resume_job_semantic_match.generate_response",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Groq unavailable"),
    ):
        with pytest.raises(RuntimeError):
            await generate_semantic_resume_job_matches(
                object(),
                resume_analysis,
                requirement_data,
            )


@pytest.mark.asyncio
async def test_invalid_input_is_rejected():
    with pytest.raises(ValueError):
        await generate_semantic_resume_job_matches(
            object(),
            [],
            {},
        )


@pytest.mark.asyncio
async def test_unrecognized_requirement_is_ignored(
    resume_analysis,
    requirement_data,
):
    ai_response = {
        "matches": [
            {
                "requirement_name": "Unrequested Skill",
                "is_matched": True,
                "match_type": "contextual",
                "evidence_source": "skills",
                "evidence_quote": "Python",
                "explanation": "Unexpected requirement.",
            }
        ]
    }

    with patch(
        "app.services.ai.resume_job_semantic_match.generate_response",
        new_callable=AsyncMock,
        return_value=json.dumps(ai_response),
    ):
        results = await generate_semantic_resume_job_matches(
            object(),
            resume_analysis,
            requirement_data,
        )

    assert len(results) == 3
    assert all(not item.is_matched for item in results)


@pytest.mark.asyncio
async def test_duplicate_ai_results_are_ignored(
    resume_analysis,
    requirement_data,
):
    ai_response = {
        "matches": [
            {
                "requirement_name": "Machine Learning",
                "is_matched": True,
                "match_type": "exact_equivalent",
                "evidence_source": "skills",
                "evidence_quote": "ML",
                "explanation": "First result.",
            },
            {
                "requirement_name": "Machine Learning",
                "is_matched": False,
                "match_type": "none",
                "evidence_source": "none",
                "evidence_quote": None,
                "explanation": "Duplicate result.",
            },
        ]
    }

    with patch(
        "app.services.ai.resume_job_semantic_match.generate_response",
        new_callable=AsyncMock,
        return_value=json.dumps(ai_response),
    ):
        results = await generate_semantic_resume_job_matches(
            object(),
            resume_analysis,
            requirement_data,
        )

    assert len(results) == 3
    assert results[0].is_matched is True
