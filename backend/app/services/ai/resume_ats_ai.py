
import json
import logging
from typing import Any

from groq import AsyncGroq

from app.schemas.resume_ats_ai import ResumeATSAIFeedback
from app.services.ai.ai_service import generate_response


logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """
You are CareerFlow's ATS compatibility feedback assistant.

Your task is to explain the results of a deterministic Python
ATS evaluation and provide useful, evidence-based suggestions.

IMPORTANT:
The deterministic ATS evaluation is the source of truth.
Never contradict or reinterpret its results.

RULES:

1. Use only information present in the supplied resume analysis
   and deterministic ATS evaluation.

2. Never invent skills, qualifications, projects, achievements,
   employment history, certifications, tools or technologies.

3. Never invent years of experience or describe the candidate
   as experienced unless the supplied data explicitly supports it.

4. Never calculate, change, estimate or predict the ATS score.

5. Never change a section's deterministic recognition status.

6. A section marked "recognized" with no issues and no
   recommendations must not receive an improvement action.

7. A section marked "not_recognized" may receive a suggestion
   to add a suitable heading, but do not invent its content.

8. A section marked "ambiguous" may receive a suggestion to
   make its heading clearer.

9. A section marked "not_applicable" must never receive an
   improvement action.

10. Do not penalize freshers for missing work experience when
    its status is "not_applicable".

11. Certifications are optional. Never describe missing
    certifications as a mandatory ATS problem.

12. Contact information is evaluated separately. Do not suggest
    adding a contact heading if contact is already recognized
    and has no reported issues.

13. Do not recommend generic changes merely to fill the
    improvement_actions list.

14. Do not suggest adding example achievements, technologies,
    projects or experience that are not supported by the data.

15. Any example must use only information already present
    in the supplied resume. If no supported example exists,
    omit the example.

16. Do not claim to have inspected visual formatting, columns,
    fonts, tables, margins or document layout.

17. Do not make unsupported claims about ATS compatibility.

18. If no actionable problems are reported, clearly state
    that no significant ATS parsing improvements are needed.

19. Strengths must also be supported by the supplied data.

20. Return valid JSON only. No Markdown code fences.

Use this exact JSON structure:

{
    "overall_feedback": "A concise evidence-based assessment",
    "strengths": [],
    "improvement_actions": [
        {
            "section": "skills",
            "priority": "high",
            "recommendation": "Specific supported improvement",
            "reason": "Why this improvement matters",
            "example": null
        }
    ]
}

Allowed sections:
contact, professional_summary, skills,
work_experience, education, projects, certifications.

Allowed priorities:
high, medium, low.

Maximum:
5 strengths
10 improvement actions.

Do not create improvement actions for sections that have
no reported problems or actionable recommendations.
"""



def _get_actionable_sections(
    evaluation_data: dict[str, Any],
) -> set[str]:
    """
    Return sections with deterministic issues,
    explicit recommendations or missing/ambiguous headings.
    """

    sections = evaluation_data.get("sections", {})

    if not isinstance(sections, dict):
        return set()

    actionable_sections = set()

    for section_name, section_data in sections.items():
        if not isinstance(section_data, dict):
            continue

        status = section_data.get("status")

        if status == "not_applicable":
            continue

        issues = section_data.get("issues", [])
        recommendations = section_data.get("recommendations", [])

        if (
            status in {"not_recognized", "ambiguous"}
            or issues
            or recommendations
        ):
            actionable_sections.add(section_name)

    # Also consider top-level deterministic recommendations.
    # Map them to sections only when their wording identifies
    # a relevant section.
    top_level_recommendations = evaluation_data.get(
        "recommendations", []
    )

    section_keywords = {
        "contact": ("contact", "email", "phone"),
        "professional_summary": (
            "professional summary",
            "summary",
            "objective",
        ),
        "skills": ("skill",),
        "work_experience": (
            "work experience",
            "employment",
            "experience",
        ),
        "education": ("education", "academic"),
        "projects": ("project",),
        "certifications": ("certification", "certificate"),
    }

    if isinstance(top_level_recommendations, list):
        for recommendation in top_level_recommendations:
            if not isinstance(recommendation, str):
                continue

            recommendation_text = recommendation.casefold()

            for section_name, keywords in section_keywords.items():
                section_data = sections.get(section_name, {})

                if not isinstance(section_data, dict):
                    continue

                if section_data.get("status") == "not_applicable":
                    continue

                if any(
                    keyword in recommendation_text
                    for keyword in keywords
                ):
                    actionable_sections.add(section_name)

    return actionable_sections


async def generate_resume_ats_feedback(
    *,
    client: AsyncGroq,
    analysis_data: dict[str, Any],
    evaluation_data: dict[str, Any],
) -> ResumeATSAIFeedback:
    """
    Generate contextual ATS compatibility feedback.

    Python remains authoritative for ATS scores,
    parsing checks and section recognition statuses.
    """

    if not isinstance(analysis_data, dict):
        raise ValueError("Invalid resume analysis data.")

    if not isinstance(evaluation_data, dict):
        raise ValueError("Invalid ATS evaluation data.")

    sections = evaluation_data.get("sections")

    if not isinstance(sections, dict):
        raise ValueError("Invalid ATS section evaluation data.")

    # Remove direct personal contact information.
    safe_analysis = {
        key: value
        for key, value in analysis_data.items()
        if key not in {
            "contact",
            "email",
            "phone",
            "address",
        }
    }

    actionable_sections = _get_actionable_sections(
        evaluation_data
    )

    user_prompt = json.dumps(
        {
            "resume_content": safe_analysis,
            "deterministic_ats_evaluation": evaluation_data,
            "actionable_sections": sorted(actionable_sections),
            "task": (
                "Explain the ATS findings using only supplied "
                "evidence. Generate improvement actions only "
                "for actionable_sections. Do not generate "
                "generic suggestions for sections without "
                "reported problems. Do not invent candidate "
                "information."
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
            temperature=0.1,
            max_tokens=1500,
            response_format={"type": "json_object"},
        )

        feedback_data = json.loads(response)

        feedback = ResumeATSAIFeedback.model_validate(
            feedback_data
        )

        # Enforce deterministic section findings in Python.
        # AI cannot create recommendations for unrelated sections.
        filtered_actions = [
            action
            for action in feedback.improvement_actions
            if action.section in actionable_sections
            and sections.get(action.section, {}).get("status")
            != "not_applicable"
        ]

        return feedback.model_copy(
            update={
                "improvement_actions": filtered_actions
            }
        )

    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        logger.warning(
            "Invalid resume ATS AI feedback response: %s",
            exc,
        )
        raise RuntimeError(
            "Unable to validate AI-generated ATS feedback."
        ) from exc

    except RuntimeError:
        logger.exception(
            "Groq resume ATS feedback generation failed."
        )
        raise

    except Exception as exc:
        logger.exception(
            "Unexpected resume ATS AI feedback error."
        )
        raise RuntimeError(
            "Resume ATS AI feedback is unavailable."
        ) from exc
