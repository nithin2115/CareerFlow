import json
import pytest
from app.services.ai import resume_quality_ai
VALID_FEEDBACK = {
    "overall_feedback": (
        "Your resume has a good foundation, with useful "
        "technical projects to demonstrate your abilities."
    ),
    "strengths": [
        "Your projects demonstrate practical technical skills."
    ],
    "improvement_actions": [
        {
            "section": "projects",
            "priority": "high",
            "recommendation": (
                "Add measurable outcomes to your project descriptions."
            ),
            "reason": (
                "Measurable outcomes help recruiters understand "
                "the impact of your work."
            ),
            "example": (
                "Improved processing time by 20%, if supported "
                "by your actual project results."
            ),
        }
    ],
}


@pytest.mark.asyncio
async def test_generate_resume_quality_feedback_success(monkeypatch):
    async def mock_generate_response(**kwargs):
        return json.dumps(VALID_FEEDBACK)

    monkeypatch.setattr(
        resume_quality_ai,
        "generate_response",
        mock_generate_response,
    )

    result = await resume_quality_ai.generate_resume_quality_feedback(
        client=object(),
        analysis_data={
            "contact": {
                "name": "Test Candidate",
                "email": "private@example.com",
                "phone": "1234567890",
            },
            "skills": ["Python", "SQL"],
            "projects": [],
        },
        evaluation_data={
            "completeness_score": 85,
            "sections": {},
        },
    )

    assert result.overall_feedback == VALID_FEEDBACK["overall_feedback"]
    assert len(result.improvement_actions) == 1
    assert result.improvement_actions[0].section == "projects"


@pytest.mark.asyncio
async def test_generate_resume_quality_feedback_excludes_contact_data(
    monkeypatch,
):
    captured_prompt = {}

    async def mock_generate_response(**kwargs):
        captured_prompt["user_prompt"] = kwargs["user_prompt"]
        return json.dumps(VALID_FEEDBACK)

    monkeypatch.setattr(
        resume_quality_ai,
        "generate_response",
        mock_generate_response,
    )

    await resume_quality_ai.generate_resume_quality_feedback(
        client=object(),
        analysis_data={
            "contact": {
                "name": "Test Candidate",
                "email": "private@example.com",
                "phone": "1234567890",
            },
            "email": "private@example.com",
            "phone": "1234567890",
            "skills": ["Python"],
        },
        evaluation_data={"completeness_score": 85},
    )

    prompt = captured_prompt["user_prompt"]

    assert "private@example.com" not in prompt
    assert "1234567890" not in prompt
    assert "Test Candidate" not in prompt


@pytest.mark.asyncio
async def test_generate_resume_quality_feedback_invalid_json(monkeypatch):
    async def mock_generate_response(**kwargs):
        return "This is not valid JSON"

    monkeypatch.setattr(
        resume_quality_ai,
        "generate_response",
        mock_generate_response,
    )

    with pytest.raises(RuntimeError, match="Unable to validate"):
        await resume_quality_ai.generate_resume_quality_feedback(
            client=object(),
            analysis_data={"skills": ["Python"]},
            evaluation_data={"completeness_score": 85},
        )


@pytest.mark.asyncio
async def test_generate_resume_quality_feedback_groq_failure(monkeypatch):
    async def mock_generate_response(**kwargs):
        raise RuntimeError("Groq API unavailable")

    monkeypatch.setattr(
        resume_quality_ai,
        "generate_response",
        mock_generate_response,
    )

    with pytest.raises(RuntimeError, match="Groq API unavailable"):
        await resume_quality_ai.generate_resume_quality_feedback(
            client=object(),
            analysis_data={"skills": ["Python"]},
            evaluation_data={"completeness_score": 85},
        )


@pytest.mark.asyncio
async def test_generate_resume_quality_feedback_invalid_schema(monkeypatch):
    invalid_feedback = {
        "overall_feedback": "Too short",
        "strengths": [],
        "improvement_actions": [],
    }

    async def mock_generate_response(**kwargs):
        return json.dumps(invalid_feedback)

    monkeypatch.setattr(
        resume_quality_ai,
        "generate_response",
        mock_generate_response,
    )

    with pytest.raises(RuntimeError, match="Unable to validate"):
        await resume_quality_ai.generate_resume_quality_feedback(
            client=object(),
            analysis_data={"skills": ["Python"]},
            evaluation_data={"completeness_score": 85},
        )
