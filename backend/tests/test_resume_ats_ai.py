
import json
from unittest.mock import AsyncMock

import pytest

from app.schemas.resume_ats_ai import ResumeATSAIFeedback
from app.services.ai.resume_ats_ai import generate_resume_ats_feedback


@pytest.fixture
def sample_analysis_data():
    return {
        "contact": {
            "name": "Candidate",
            "email": "candidate@example.com",
            "phone": "+919876543210",
        },
        "professional_summary": "Python developer.",
        "skills": ["Python", "SQL", "FastAPI"],
        "projects": ["CareerFlow"],
    }


@pytest.fixture
def sample_evaluation_data():
    return {
        "ats_score": 85,
        "sections": {
            "contact": {"status": "recognized"},
            "skills": {"status": "recognized"},
            "projects": {"status": "recognized"},
            "work_experience": {"status": "not_applicable"},
        },
        "recommendations": [
            "Use a standard education heading."
        ],
    }


@pytest.fixture
def valid_feedback():
    return {
        "overall_feedback": (
            "Your resume has good ATS compatibility, "
            "with a few areas that can be improved."
        ),
        "strengths": [
            "Your skills section uses a recognizable heading."
        ],
        "improvement_actions": [
            {
                "section": "education",
                "priority": "medium",
                "recommendation": (
                    "Use a standard Education heading "
                    "for better section recognition."
                ),
                "reason": (
                    "Standard headings help ATS software "
                    "identify your academic qualifications."
                ),
                "example": "Education",
            }
        ],
    }


@pytest.mark.asyncio
async def test_generate_resume_ats_feedback_success(
    sample_analysis_data,
    sample_evaluation_data,
    valid_feedback,
):
    client = AsyncMock()

    client_response = json.dumps(valid_feedback)

    from app.services.ai import resume_ats_ai

    resume_ats_ai.generate_response = AsyncMock(
        return_value=client_response
    )

    result = await generate_resume_ats_feedback(
        client=client,
        analysis_data=sample_analysis_data,
        evaluation_data=sample_evaluation_data,
    )

    assert isinstance(result, ResumeATSAIFeedback)
    assert result.overall_feedback == valid_feedback["overall_feedback"]
    assert len(result.improvement_actions) == 1

    prompt = resume_ats_ai.generate_response.call_args.kwargs[
        "user_prompt"
    ]

    assert "candidate@example.com" not in prompt
    assert "+919876543210" not in prompt
    assert "Candidate" not in prompt


@pytest.mark.asyncio
async def test_generate_resume_ats_feedback_invalid_analysis():
    client = AsyncMock()

    with pytest.raises(ValueError):
        await generate_resume_ats_feedback(
            client=client,
            analysis_data=[],
            evaluation_data={},
        )


@pytest.mark.asyncio
async def test_generate_resume_ats_feedback_invalid_evaluation():
    client = AsyncMock()

    with pytest.raises(ValueError):
        await generate_resume_ats_feedback(
            client=client,
            analysis_data={},
            evaluation_data=[],
        )


@pytest.mark.asyncio
async def test_generate_resume_ats_feedback_invalid_json(
    sample_analysis_data,
    sample_evaluation_data,
):
    from app.services.ai import resume_ats_ai

    resume_ats_ai.generate_response = AsyncMock(
        return_value="Invalid JSON"
    )

    with pytest.raises(RuntimeError):
        await generate_resume_ats_feedback(
            client=AsyncMock(),
            analysis_data=sample_analysis_data,
            evaluation_data=sample_evaluation_data,
        )


@pytest.mark.asyncio
async def test_generate_resume_ats_feedback_invalid_schema(
    sample_analysis_data,
    sample_evaluation_data,
):
    from app.services.ai import resume_ats_ai

    invalid_response = json.dumps({
        "overall_feedback": "Short",
        "strengths": [],
        "improvement_actions": [],
    })

    resume_ats_ai.generate_response = AsyncMock(
        return_value=invalid_response
    )

    with pytest.raises(RuntimeError):
        await generate_resume_ats_feedback(
            client=AsyncMock(),
            analysis_data=sample_analysis_data,
            evaluation_data=sample_evaluation_data,
        )


@pytest.mark.asyncio
async def test_generate_resume_ats_feedback_groq_failure(
    sample_analysis_data,
    sample_evaluation_data,
):
    from app.services.ai import resume_ats_ai

    resume_ats_ai.generate_response = AsyncMock(
        side_effect=RuntimeError("Groq unavailable")
    )

    with pytest.raises(RuntimeError):
        await generate_resume_ats_feedback(
            client=AsyncMock(),
            analysis_data=sample_analysis_data,
            evaluation_data=sample_evaluation_data,
        )
