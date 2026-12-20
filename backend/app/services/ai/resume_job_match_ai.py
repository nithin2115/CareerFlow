
import json
from typing import Any

from pydantic import ValidationError

from app.schemas.resume_job_match import ResumeJobMatchAIExplanation
from app.services.ai.ai_service import generate_response


SYSTEM_PROMPT = """
You are an expert career advisor explaining resume-to-job compatibility.

Your task is to explain an already calculated resume-to-job matching result.

STRICT RULES:

1. The matching score is calculated by a deterministic Python algorithm.
2. Never calculate, modify, increase, decrease, or reinterpret the score.
3. Never invent skills, qualifications, experience, projects, or achievements.
4. Use only the information provided in the matching result.
5. Clearly distinguish between missing information and missing skills.
6. Do not claim that a candidate lacks a skill merely because it is
   not mentioned in the resume. Say that the skill is not evidenced
   in the available resume information.
7. Do not make hiring or rejection decisions.
8. Provide practical and realistic recommendations.
9. Keep explanations clear, professional, and concise.

Return valid JSON with exactly these fields:

{
    "summary": "A concise explanation of the match result.",
    "strengths": [
        "Evidence-based candidate strength."
    ],
    "improvement_areas": [
        "Evidence-based improvement area."
    ],
    "recommendations": [
        "Practical recommendation for the candidate."
    ]
}

Do not include Markdown formatting or additional text.
"""


async def generate_resume_job_match_explanation(
    client: Any,
    match_result: dict[str, Any],
) -> ResumeJobMatchAIExplanation:
    """
    Generate an AI explanation for a deterministic resume-job match.

    The AI explains the existing result. It must never calculate
    or modify the matching score.
    """

    if client is None:
        raise RuntimeError("Groq client is not available.")

    if not isinstance(match_result, dict):
        raise ValueError("Match result must be a dictionary.")

    user_prompt = f"""
Explain the following resume-to-job matching result.

Matching result:
{json.dumps(match_result, ensure_ascii=False, indent=2)}

Generate:
- A concise overall summary.
- Evidence-based strengths.
- Areas that need improvement.
- Practical recommendations for the candidate.

Remember:
- Do not modify or recalculate any score.
- Do not invent candidate information.
- Only use the supplied matching result.
"""

    response = await generate_response(
        client=client,
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
        temperature=0.2,
        max_tokens=1500,
        response_format={"type": "json_object"},
    )

    try:
        explanation_data = json.loads(response)

        return ResumeJobMatchAIExplanation.model_validate(
            explanation_data
        )

    except (json.JSONDecodeError, ValidationError) as exc:
        raise ValueError(
            "Groq returned an invalid resume match explanation."
        ) from exc
