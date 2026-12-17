
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from app.models.resume_ats_analysis import ResumeATSAnalysis
from app.schemas.resume_ats import (
    ATSParsingChecks,
    ATSSectionResult,
    ResumeATSAnalysisResponse,
    ResumeATSSections,
)
from app.services.ai.resume_ats_service_DB import (
    save_ats_evaluation,
    get_ats_evaluation,
    get_resume_ats_history,
    update_ats_ai_feedback,
)


@pytest.fixture
def sample_ats_evaluation():
    sections = ResumeATSSections(
        contact=ATSSectionResult(status="recognized"),
        professional_summary=ATSSectionResult(status="recognized"),
        skills=ATSSectionResult(status="recognized"),
        work_experience=ATSSectionResult(status="not_applicable"),
        education=ATSSectionResult(status="recognized"),
        projects=ATSSectionResult(status="recognized"),
        certifications=ATSSectionResult(status="recognized"),
    )

    parsing_checks = ATSParsingChecks(
        extraction_successful=True,
        total_pages=2,
        pages_with_text=2,
        text_length=1500,
        reading_order_issues=[],
        extraction_issues=[],
    )

    return ResumeATSAnalysisResponse(
        resume_id=1,
        analysis_id=10,
        ats_score=100,
        sections=sections,
        parsing_checks=parsing_checks,
        recommendations=[],
        ai_feedback=None,
        ai_feedback_status="pending",
        evaluated_at=datetime.now(timezone.utc),
    )


def test_save_new_ats_evaluation(sample_ats_evaluation):
    db = MagicMock()
    db.scalar.return_value = None

    result = save_ats_evaluation(
        db=db,
        evaluation=sample_ats_evaluation,
    )

    db.add.assert_called_once()
    db.flush.assert_called_once()
    db.refresh.assert_called_once_with(db.add.call_args[0][0])

    assert isinstance(result, ResumeATSAnalysis)
    assert result.resume_id == 1
    assert result.analysis_id == 10
    assert result.ats_score == 100
    assert result.parsing_checks["total_pages"] == 2


def test_update_existing_ats_evaluation(sample_ats_evaluation):
    db = MagicMock()

    existing = ResumeATSAnalysis(
        id=5,
        resume_id=1,
        analysis_id=10,
        ats_score=70,
        sections={},
        parsing_checks={},
        recommendations=[],
        ai_feedback=None,
        ai_feedback_status="pending",
    )

    db.scalar.return_value = existing

    result = save_ats_evaluation(
        db=db,
        evaluation=sample_ats_evaluation,
    )

    assert result is existing
    assert result.ats_score == 100
    assert result.sections["contact"]["status"] == "recognized"
    assert result.parsing_checks["total_pages"] == 2

    db.add.assert_not_called()
    db.flush.assert_called_once()
    db.refresh.assert_called_once_with(existing)


def test_get_ats_evaluation():
    db = MagicMock()

    expected = MagicMock(spec=ResumeATSAnalysis)
    db.scalar.return_value = expected

    result = get_ats_evaluation(
        db=db,
        analysis_id=10,
    )

    assert result is expected
    db.scalar.assert_called_once()


def test_get_ats_evaluation_not_found():
    db = MagicMock()
    db.scalar.return_value = None

    result = get_ats_evaluation(
        db=db,
        analysis_id=999,
    )

    assert result is None


def test_get_resume_ats_history():
    db = MagicMock()

    expected = [
        MagicMock(spec=ResumeATSAnalysis),
        MagicMock(spec=ResumeATSAnalysis),
    ]

    db.scalars.return_value.all.return_value = expected

    result = get_resume_ats_history(
        db=db,
        resume_id=1,
    )

    assert result == expected
    db.scalars.assert_called_once()


def test_update_ats_ai_feedback():
    db = MagicMock()

    existing = ResumeATSAnalysis(
        id=5,
        resume_id=1,
        analysis_id=10,
        ats_score=85,
        sections={},
        parsing_checks={},
        recommendations=[],
        ai_feedback=None,
        ai_feedback_status="pending",
    )

    db.scalar.return_value = existing

    feedback = {
        "summary": "Your resume is ATS-friendly.",
        "suggestions": ["Use consistent section headings."],
    }

    result = update_ats_ai_feedback(
        db=db,
        analysis_id=10,
        feedback=feedback,
        status="completed",
    )

    assert result is existing
    assert result.ai_feedback == feedback
    assert result.ai_feedback_status == "completed"

    db.flush.assert_called_once()
    db.refresh.assert_called_once_with(existing)


def test_update_ats_ai_feedback_preserves_previous_feedback():
    db = MagicMock()

    previous_feedback = {
        "summary": "Previous ATS feedback.",
        "suggestions": ["Improve section headings."],
    }

    existing = ResumeATSAnalysis(
        id=5,
        resume_id=1,
        analysis_id=10,
        ats_score=85,
        sections={},
        parsing_checks={},
        recommendations=[],
        ai_feedback=previous_feedback,
        ai_feedback_status="completed",
    )

    db.scalar.return_value = existing

    result = update_ats_ai_feedback(
        db=db,
        analysis_id=10,
        feedback=None,
        status="failed",
    )

    assert result is existing
    assert result.ai_feedback == previous_feedback
    assert result.ai_feedback_status == "failed"


def test_update_ats_ai_feedback_not_found():
    db = MagicMock()
    db.scalar.return_value = None

    result = update_ats_ai_feedback(
        db=db,
        analysis_id=999,
        feedback=None,
        status="failed",
    )

    assert result is None


def test_update_ats_ai_feedback_rejects_invalid_status():
    db = MagicMock()

    with pytest.raises(ValueError):
        update_ats_ai_feedback(
            db=db,
            analysis_id=10,
            feedback=None,
            status="unknown",
        )
