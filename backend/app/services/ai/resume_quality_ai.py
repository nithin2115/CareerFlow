import json
import logging
from typing import Any
from groq import AsyncGroq
from app.schemas.resume_quality_ai import ResumeQualityAIFeedback
from app.services.ai.ai_service import generate_response
logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """
You are an expert resume improvement assistant for CareerFlow.

Your responsibility is to provide specific, honest and actionable
resume improvement suggestions.

Rules:
1. Analyze only the resume information provided.
2. Never invent skills, qualifications, projects, achievements,
   employment history or certifications.
3. Do not penalize freshers for having no work experience.
4. Do not treat optional certifications as mandatory.
5. Respect the deterministic Python evaluation statuses.
6. Do not calculate or change the resume completeness score.
7. Give practical suggestions based on the candidate's actual content.
8. Prioritize improvements by their potential impact.
9. Return valid JSON only.
10. Do not include Markdown code fences.

Use this exact JSON structure:

{
    "overall_feedback": "A concise assessment",
    "strengths": [
        "An existing strength"
    ],
    "improvement_actions": [
        {
            "section": "projects",
            "priority": "high",
            "recommendation": "Specific improvement",
            "reason": "Why it matters",
            "example": "Optional example"
        }
    ]
}

Allowed sections:
contact, professional_summary, skills, work_experience,
education, projects, certifications.

Allowed priorities:
high, medium, low.

Return no more than 5 strengths and 10 improvement actions.
"""


async def generate_resume_quality_feedback(
    *,
    client: AsyncGroq,
    analysis_data: dict[str, Any],
    evaluation_data: dict[str, Any],
) -> ResumeQualityAIFeedback:
    """
    Generate contextual resume improvement feedback.

    Python remains authoritative for completeness scores,
    section statuses and deterministic recommendations.
    """

    if not isinstance(analysis_data, dict):
        raise ValueError("Invalid resume analysis data.")

    if not isinstance(evaluation_data, dict):
        raise ValueError("Invalid resume evaluation data.")

    # Exclude direct contact details before sending data to Groq.
    safe_analysis = {
        key: value
        for key, value in analysis_data.items()
        if key not in {"contact", "email", "phone", "address"}
    }

    user_prompt = json.dumps(
        {
            "resume_content": safe_analysis,
            "deterministic_evaluation": evaluation_data,
            "task": (
                "Review the resume and provide personalized "
                "improvement suggestions. Preserve all existing "
                "facts and do not invent information."
            ),
        },
        ensure_ascii=False,
        default=str,
    )

    try:
        response = await generate_response(
            client=client,
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.2,
            max_tokens=1500,
            response_format={"type": "json_object"},
        )

        feedback_data = json.loads(response)

        return ResumeQualityAIFeedback.model_validate(
            feedback_data
        )

    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        logger.warning(
            "Invalid resume quality AI feedback response: %s",
            exc,
        )
        raise RuntimeError(
            "Unable to validate AI-generated resume feedback."
        ) from exc

    except RuntimeError:
        logger.exception(
            "Groq resume quality feedback generation failed."
        )
        raise

    except Exception as exc:
        logger.exception(
            "Unexpected resume quality AI feedback error."
        )
        raise RuntimeError(
            "Resume quality AI feedback is unavailable."
        ) from exc
