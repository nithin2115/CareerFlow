
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from app.models.resume_quality import ResumeQuality
from app.schemas.resume_quality import (
    ResumeQualityCheckResponse,
    ResumeQualitySections,
    ResumeSectionQuality,
)
from app.services.ai.resume_quality_service_DB import (
    save_quality_evaluation,
    get_quality_evaluation,
    get_resume_quality_history,
)


@pytest.fixture
def sample_evaluation():
    sections = ResumeQualitySections(
        contact=ResumeSectionQuality(status="complete"),
        professional_summary=ResumeSectionQuality(status="complete"),
        skills=ResumeSectionQuality(status="complete"),
        work_experience=ResumeSectionQuality(
            status="not_applicable"
        ),
        education=ResumeSectionQuality(status="complete"),
        projects=ResumeSectionQuality(status="complete"),
        certifications=ResumeSectionQuality(
            status="not_applicable"
        ),
    )

    return ResumeQualityCheckResponse(
        resume_id=1,
        analysis_id=10,
        completeness_score=100,
        sections=sections,
        recommendations=["Add relevant projects."],
        evaluated_at=datetime.now(timezone.utc),
    )


def test_save_new_quality_evaluation(sample_evaluation):
    db = MagicMock()
    db.scalar.return_value = None

    result = save_quality_evaluation(
        db=db,
        evaluation=sample_evaluation,
    )

    db.add.assert_called_once()
    db.flush.assert_called_once()
    db.refresh.assert_called_once_with(db.add.call_args[0][0])

    assert isinstance(result, ResumeQuality)
    assert result.resume_id == 1
    assert result.analysis_id == 10
    assert result.completeness_score == 100


def test_update_existing_quality_evaluation(sample_evaluation):
    db = MagicMock()

    existing = ResumeQuality(
        id=5,
        resume_id=1,
        analysis_id=10,
        completeness_score=70,
        sections={},
        recommendations=[],
    )

    db.scalar.return_value = existing

    result = save_quality_evaluation(
        db=db,
        evaluation=sample_evaluation,
    )

    assert result is existing
    assert result.completeness_score == 100
    assert result.sections["contact"]["status"] == "complete"
    assert result.recommendations == ["Add relevant projects."]

    db.add.assert_not_called()
    db.flush.assert_called_once()
    db.refresh.assert_called_once_with(existing)


def test_get_quality_evaluation():
    db = MagicMock()

    expected = MagicMock(spec=ResumeQuality)
    db.scalar.return_value = expected

    result = get_quality_evaluation(
        db=db,
        analysis_id=10,
    )

    assert result is expected
    db.scalar.assert_called_once()


def test_get_quality_evaluation_not_found():
    db = MagicMock()
    db.scalar.return_value = None

    result = get_quality_evaluation(
        db=db,
        analysis_id=999,
    )

    assert result is None


def test_get_resume_quality_history():
    db = MagicMock()

    expected = [
        MagicMock(spec=ResumeQuality),
        MagicMock(spec=ResumeQuality),
    ]

    db.scalars.return_value.all.return_value = expected

    result = get_resume_quality_history(
        db=db,
        resume_id=1,
    )

    assert result == expected
    db.scalars.assert_called_once()
