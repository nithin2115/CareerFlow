
from types import SimpleNamespace

import pytest

from app.services.ai.resume_comparison_service import (
    compare_resume_analyses,
)


def make_analysis(
    analysis_id=1,
    resume_id=10,
    version=1,
    data=None,
):
    return SimpleNamespace(
        id=analysis_id,
        resume_id=resume_id,
        analysis_version=version,
        analysis_data=data or {},
    )


def make_ats(score):
    return SimpleNamespace(ats_score=score)


def make_quality(score):
    return SimpleNamespace(completeness_score=score)


def test_compare_added_removed_and_unchanged_skills():
    old = make_analysis(
        data={
            "skills": [
                {"name": "Python"},
                {"name": "Java"},
                {"name": "SQL"},
            ]
        }
    )

    new = make_analysis(
        analysis_id=2,
        resume_id=20,
        data={
            "skills": [
                {"name": "python"},
                {"name": "Docker"},
                {"name": "SQL"},
            ]
        },
    )

    result = compare_resume_analyses(
        old_analysis=old,
        new_analysis=new,
    )

    assert result.skills.added == ["Docker"]
    assert result.skills.removed == ["Java"]
    assert set(result.skills.unchanged) == {"python", "SQL"}


def test_compare_added_project():
    old = make_analysis(data={"projects": []})

    new = make_analysis(
        analysis_id=2,
        resume_id=20,
        data={
            "projects": [
                {
                    "name": "CareerFlow",
                    "description": "AI recruitment platform",
                    "technologies": ["Python", "FastAPI"],
                }
            ]
        },
    )

    result = compare_resume_analyses(
        old_analysis=old,
        new_analysis=new,
    )

    assert len(result.project_changes) == 1
    assert result.project_changes[0].change_type == "added"


def test_compare_removed_project():
    old = make_analysis(
        data={
            "projects": [
                {
                    "name": "Old Project",
                    "description": "Old description",
                    "technologies": ["Python"],
                }
            ]
        }
    )

    new = make_analysis(
        analysis_id=2,
        resume_id=20,
        data={"projects": []},
    )

    result = compare_resume_analyses(
        old_analysis=old,
        new_analysis=new,
    )

    assert result.project_changes[0].change_type == "removed"


def test_compare_changed_project():
    old = make_analysis(
        data={
            "projects": [
                {
                    "name": "CareerFlow",
                    "description": "Basic recruitment application",
                    "technologies": ["Python"],
                }
            ]
        }
    )

    new = make_analysis(
        analysis_id=2,
        resume_id=20,
        data={
            "projects": [
                {
                    "name": "CareerFlow",
                    "description": "AI-powered recruitment platform",
                    "technologies": ["Python", "FastAPI"],
                }
            ]
        },
    )

    result = compare_resume_analyses(
        old_analysis=old,
        new_analysis=new,
    )

    assert len(result.project_changes) == 1
    assert result.project_changes[0].change_type == "changed"


def test_compare_added_experience():
    old = make_analysis(data={"work_experience": []})

    new = make_analysis(
        analysis_id=2,
        resume_id=20,
        data={
            "work_experience": [
                {
                    "company": "ABC Technologies",
                    "job_title": "Python Developer",
                    "start_date": "2026-01",
                    "end_date": "Present",
                    "responsibilities": ["Develop APIs"],
                    "technologies": ["Python", "FastAPI"],
                }
            ]
        },
    )

    result = compare_resume_analyses(
        old_analysis=old,
        new_analysis=new,
    )

    assert len(result.experience_changes) == 1
    assert result.experience_changes[0].change_type == "added"


def test_compare_changed_experience():
    old = make_analysis(
        data={
            "work_experience": [
                {
                    "company": "ABC Technologies",
                    "job_title": "Developer",
                    "responsibilities": ["Develop APIs"],
                }
            ]
        }
    )

    new = make_analysis(
        analysis_id=2,
        resume_id=20,
        data={
            "work_experience": [
                {
                    "company": "ABC Technologies",
                    "job_title": "Developer",
                    "responsibilities": [
                        "Develop APIs",
                        "Write automated tests",
                    ],
                }
            ]
        },
    )

    result = compare_resume_analyses(
        old_analysis=old,
        new_analysis=new,
    )

    assert len(result.experience_changes) == 1
    assert result.experience_changes[0].change_type == "changed"


def test_compare_ats_and_quality_scores():
    old = make_analysis()
    new = make_analysis(analysis_id=2, resume_id=20)

    result = compare_resume_analyses(
        old_analysis=old,
        new_analysis=new,
        old_ats_evaluation=make_ats(65),
        new_ats_evaluation=make_ats(82),
        old_quality_evaluation=make_quality(70),
        new_quality_evaluation=make_quality(85),
    )

    assert result.ats_score.difference == 17
    assert result.quality_score.difference == 15
    assert result.ats_score.status == "available"
    assert result.quality_score.status == "available"


def test_missing_evaluations_are_unavailable():
    old = make_analysis()
    new = make_analysis(analysis_id=2, resume_id=20)

    result = compare_resume_analyses(
        old_analysis=old,
        new_analysis=new,
    )

    assert result.ats_score.status == "unavailable"
    assert result.ats_score.difference is None

    assert result.quality_score.status == "unavailable"
    assert result.quality_score.difference is None


def test_historical_analysis_comparison():
    old = make_analysis(
        analysis_id=1,
        resume_id=10,
        version=1,
    )

    new = make_analysis(
        analysis_id=2,
        resume_id=10,
        version=2,
    )

    result = compare_resume_analyses(
        old_analysis=old,
        new_analysis=new,
        comparison_type="historical_analyses",
    )

    assert result.comparison_type == "historical_analyses"
    assert result.old_resume_id == result.new_resume_id
    assert result.old_analysis_version == 1
    assert result.new_analysis_version == 2


def test_reject_same_analysis():
    analysis = make_analysis()

    with pytest.raises(ValueError):
        compare_resume_analyses(
            old_analysis=analysis,
            new_analysis=analysis,
        )


def test_reject_same_resume_for_different_resume_comparison():
    old = make_analysis(analysis_id=1, resume_id=10)
    new = make_analysis(analysis_id=2, resume_id=10)

    with pytest.raises(ValueError):
        compare_resume_analyses(
            old_analysis=old,
            new_analysis=new,
        )


def test_reject_different_resumes_for_historical_comparison():
    old = make_analysis(analysis_id=1, resume_id=10)
    new = make_analysis(analysis_id=2, resume_id=20)

    with pytest.raises(ValueError):
        compare_resume_analyses(
            old_analysis=old,
            new_analysis=new,
            comparison_type="historical_analyses",
        )


def test_reject_invalid_comparison_type():
    old = make_analysis()
    new = make_analysis(analysis_id=2, resume_id=20)

    with pytest.raises(ValueError):
        compare_resume_analyses(
            old_analysis=old,
            new_analysis=new,
            comparison_type="invalid",
        )


def test_missing_analysis_data_is_handled():
    old = make_analysis(data=None)
    new = make_analysis(
        analysis_id=2,
        resume_id=20,
        data=None,
    )

    result = compare_resume_analyses(
        old_analysis=old,
        new_analysis=new,
    )

    assert result.skills.added == []
    assert result.skills.removed == []
    assert result.experience_changes == []
    assert result.project_changes == []
