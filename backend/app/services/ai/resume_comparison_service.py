
from typing import Any

from app.schemas.resume_comparison import (
    ResumeComparisonResult,
    ResumeEntryChange,
    ResumeScoreComparison,
    ResumeSkillsComparison,
)


def _normalize(value: Any) -> str:
    """Normalize text for case-insensitive matching."""
    if value is None:
        return ""

    return " ".join(str(value).casefold().split())


def _normalize_list(values: Any) -> list[str]:
    """Normalize a list of strings while preserving order."""
    if not isinstance(values, list):
        return []

    result = []
    seen = set()

    for value in values:
        normalized = _normalize(value)

        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)

    return result


def _compare_skills(
    old_skills: Any,
    new_skills: Any,
) -> ResumeSkillsComparison:
    """
    Compare skills using their names.

    Category and evidence changes do not make a skill
    newly added or removed.
    """

    def extract_names(skills: Any) -> dict[str, str]:
        result = {}

        if not isinstance(skills, list):
            return result

        for skill in skills:
            if not isinstance(skill, dict):
                continue

            original_name = skill.get("name")
            normalized_name = _normalize(original_name)

            if normalized_name and normalized_name not in result:
                result[normalized_name] = str(original_name).strip()

        return result

    old_map = extract_names(old_skills)
    new_map = extract_names(new_skills)

    old_names = set(old_map)
    new_names = set(new_map)

    return ResumeSkillsComparison(
        added=[
            new_map[name]
            for name in new_map
            if name not in old_names
        ],
        removed=[
            old_map[name]
            for name in old_map
            if name not in new_names
        ],
        unchanged=[
            new_map[name]
            for name in new_map
            if name in old_names
        ],
    )


def _entry_identity(
    entry: dict[str, Any],
    section: str,
) -> tuple[str, ...] | None:
    """
    Build a stable identity for matching entries.

    Experience: company + job title.
    Projects: project name.

    Entries without sufficient identity are treated as
    unmatched instead of being incorrectly paired.
    """

    if section == "work_experience":
        company = _normalize(entry.get("company"))
        job_title = _normalize(entry.get("job_title"))

        if not company and not job_title:
            return None

        return company, job_title

    if section == "projects":
        name = _normalize(entry.get("name"))

        if not name:
            return None

        return (name,)

    raise ValueError(f"Unsupported comparison section: {section}")


def _entry_signature(entry: dict[str, Any]) -> tuple:
    """Create a stable representation for detecting changes."""

    def freeze(value: Any) -> Any:
        if isinstance(value, dict):
            return tuple(
                sorted(
                    (str(key), freeze(item))
                    for key, item in value.items()
                )
            )

        if isinstance(value, list):
            # List order is not meaningful for technologies
            # or responsibilities in this comparison.
            normalized_items = [freeze(item) for item in value]
            return tuple(
                sorted(normalized_items, key=repr)
            )

        if isinstance(value, str):
            return _normalize(value)

        return value

    return freeze(entry)


def _compare_entries(
    old_entries: Any,
    new_entries: Any,
    section: str,
) -> list[ResumeEntryChange]:
    """
    Compare experience or project entries.

    Matching entries are identified by stable business fields,
    not their position in the JSON list.
    """

    if not isinstance(old_entries, list):
        old_entries = []

    if not isinstance(new_entries, list):
        new_entries = []

    old_items = [
        item for item in old_entries
        if isinstance(item, dict)
    ]

    new_items = [
        item for item in new_entries
        if isinstance(item, dict)
    ]

    unmatched_new_indices = set(range(len(new_items)))
    changes: list[ResumeEntryChange] = []

    for old_item in old_items:
        old_identity = _entry_identity(old_item, section)

        if old_identity is None:
            changes.append(
                ResumeEntryChange(
                    change_type="removed",
                    old_entry=old_item,
                )
            )
            continue

        matching_index = next(
            (
                index
                for index in unmatched_new_indices
                if _entry_identity(new_items[index], section)
                == old_identity
            ),
            None,
        )

        if matching_index is None:
            changes.append(
                ResumeEntryChange(
                    change_type="removed",
                    old_entry=old_item,
                )
            )
            continue

        new_item = new_items[matching_index]
        unmatched_new_indices.remove(matching_index)

        if (
            _entry_signature(old_item)
            != _entry_signature(new_item)
        ):
            changes.append(
                ResumeEntryChange(
                    change_type="changed",
                    old_entry=old_item,
                    new_entry=new_item,
                )
            )

    for index in sorted(unmatched_new_indices):
        changes.append(
            ResumeEntryChange(
                change_type="added",
                new_entry=new_items[index],
            )
        )

    return changes


def _compare_scores(
    old_score: int | None,
    new_score: int | None,
) -> ResumeScoreComparison:
    """
    Compare two stored scores.

    Missing evaluations are unavailable, never zero.
    """

    if old_score is None or new_score is None:
        return ResumeScoreComparison(
            status="unavailable",
            old_score=old_score,
            new_score=new_score,
            difference=None,
        )

    return ResumeScoreComparison(
        status="available",
        old_score=old_score,
        new_score=new_score,
        difference=new_score - old_score,
    )


def compare_resume_analyses(
    *,
    old_analysis: Any,
    new_analysis: Any,
    old_ats_evaluation: Any | None = None,
    new_ats_evaluation: Any | None = None,
    old_quality_evaluation: Any | None = None,
    new_quality_evaluation: Any | None = None,
    comparison_type: str = "different_resumes",
) -> ResumeComparisonResult:
    """
    Generate a deterministic comparison between two ResumeAnalysis
    database records.

    This function does not query the database or call an AI model.
    The caller must validate ownership and record relationships.
    """

    if old_analysis is None or new_analysis is None:
        raise ValueError("Both resume analyses are required.")

    if old_analysis.id == new_analysis.id:
        raise ValueError(
            "Cannot compare an analysis with itself."
        )

    if comparison_type not in (
        "different_resumes",
        "historical_analyses",
    ):
        raise ValueError("Invalid comparison type.")

    if comparison_type == "historical_analyses":
        if old_analysis.resume_id != new_analysis.resume_id:
            raise ValueError(
                "Historical analyses must belong to the same resume."
            )

    elif old_analysis.resume_id == new_analysis.resume_id:
        raise ValueError(
            "Different-resume comparison requires two different resumes."
        )

    old_data = old_analysis.analysis_data or {}
    new_data = new_analysis.analysis_data or {}

    if not isinstance(old_data, dict) or not isinstance(new_data, dict):
        raise ValueError(
            "Resume analysis data must be valid JSON objects."
        )

    old_ats_score = (
        old_ats_evaluation.ats_score
        if old_ats_evaluation is not None
        else None
    )

    new_ats_score = (
        new_ats_evaluation.ats_score
        if new_ats_evaluation is not None
        else None
    )

    old_quality_score = (
        old_quality_evaluation.completeness_score
        if old_quality_evaluation is not None
        else None
    )

    new_quality_score = (
        new_quality_evaluation.completeness_score
        if new_quality_evaluation is not None
        else None
    )

    return ResumeComparisonResult(
        comparison_type=comparison_type,

        old_resume_id=old_analysis.resume_id,
        new_resume_id=new_analysis.resume_id,

        old_analysis_id=old_analysis.id,
        new_analysis_id=new_analysis.id,

        old_analysis_version=old_analysis.analysis_version,
        new_analysis_version=new_analysis.analysis_version,

        skills=_compare_skills(
            old_data.get("skills"),
            new_data.get("skills"),
        ),

        experience_changes=_compare_entries(
            old_data.get("work_experience"),
            new_data.get("work_experience"),
            "work_experience",
        ),

        project_changes=_compare_entries(
            old_data.get("projects"),
            new_data.get("projects"),
            "projects",
        ),

        ats_score=_compare_scores(
            old_ats_score,
            new_ats_score,
        ),

        quality_score=_compare_scores(
            old_quality_score,
            new_quality_score,
        ),
    )
