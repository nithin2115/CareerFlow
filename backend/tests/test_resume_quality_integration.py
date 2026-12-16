import pytest
from sqlalchemy.exc import IntegrityError
from app.models.user import User
from app.models.candidate_profile import CandidateProfile
from app.models.resume import Resume
from app.models.resume_analysis import ResumeAnalysis
from app.models.resume_quality import ResumeQuality
from app.services.ai.resume_quality_service_DB import (
    save_quality_evaluation,
    get_quality_evaluation,
    get_resume_quality_history,
)

from app.schemas.resume_quality import (
    ResumeQualityCheckResponse,
    ResumeQualitySections,
    ResumeSectionQuality,
)
from app.services.ai.resume_quality_service_DB import (
    update_resume_quality_ai_feedback,
)

from app.schemas.resume_quality_ai import ResumeQualityAIFeedback

def create_resume_analysis(db_session):
    user = User(
        username="integration_candidate",
        name="Integration Candidate",
        email="integration_candidate@example.com",
        password_hash="test_hash_only",
    )
    db_session.add(user)
    db_session.flush()

    profile = CandidateProfile(user_id=user.id)
    db_session.add(profile)
    db_session.flush()

    resume = Resume(
        candidate_profile_id=profile.id,
        original_filename="integration_resume.pdf",
        file_path="test/integration_resume.pdf",
        file_type="application/pdf",
        file_size=1024,
    )
    db_session.add(resume)
    db_session.flush()

    analysis = ResumeAnalysis(
        resume_id=resume.id,
        analysis_version=1,
        analysis_data={"skills": ["Python", "SQL"]},
        model_name="test-model",
    )
    db_session.add(analysis)
    db_session.flush()

    return resume, analysis


def create_evaluation(resume_id, analysis_id, score=85):
    sections = ResumeQualitySections(
        contact=ResumeSectionQuality(status="complete"),
        professional_summary=ResumeSectionQuality(status="complete"),
        skills=ResumeSectionQuality(status="complete"),
        work_experience=ResumeSectionQuality(status="not_applicable"),
        education=ResumeSectionQuality(status="complete"),
        projects=ResumeSectionQuality(status="complete"),
        certifications=ResumeSectionQuality(status="not_applicable"),
    )

    return ResumeQualityCheckResponse(
        resume_id=resume_id,
        analysis_id=analysis_id,
        completeness_score=score,
        sections=sections,
        recommendations=["Add more project details"],
        evaluated_at="2026-12-16T07:00:00Z",
    )


def test_save_quality_evaluation_to_postgres(db_session):
    resume, analysis = create_resume_analysis(db_session)
    evaluation = create_evaluation(resume.id, analysis.id)

    saved = save_quality_evaluation(db_session, evaluation)
    db_session.commit()

    result = get_quality_evaluation(db_session, analysis.id)

    assert saved.id is not None
    assert result is not None
    assert result.resume_id == resume.id
    assert result.analysis_id == analysis.id
    assert result.completeness_score == 85


def test_update_existing_quality_evaluation(db_session):
    resume, analysis = create_resume_analysis(db_session)

    first = create_evaluation(resume.id, analysis.id, 70)
    saved_first = save_quality_evaluation(db_session, first)
    db_session.flush()

    second = create_evaluation(resume.id, analysis.id, 95)
    saved_second = save_quality_evaluation(db_session, second)
    db_session.commit()

    result = get_quality_evaluation(db_session, analysis.id)

    assert saved_first.id == saved_second.id
    assert result.completeness_score == 95


def test_get_quality_evaluation_from_postgres(db_session):
    resume, analysis = create_resume_analysis(db_session)
    evaluation = create_evaluation(resume.id, analysis.id)

    save_quality_evaluation(db_session, evaluation)
    db_session.commit()

    result = get_quality_evaluation(db_session, analysis.id)

    assert result is not None
    assert result.analysis_id == analysis.id


def test_get_missing_quality_evaluation(db_session):
    result = get_quality_evaluation(db_session, 999999)

    assert result is None


def test_get_resume_quality_history_from_postgres(db_session):
    resume, analysis = create_resume_analysis(db_session)
    evaluation = create_evaluation(resume.id, analysis.id)

    save_quality_evaluation(db_session, evaluation)
    db_session.commit()

    history = get_resume_quality_history(db_session, resume.id)

    assert len(history) == 1
    assert history[0].resume_id == resume.id
    assert history[0].analysis_id == analysis.id

def test_database_rejects_duplicate_analysis_id(db_session):
    resume, analysis = create_resume_analysis(db_session)

    first = ResumeQuality(
        resume_id=resume.id,
        analysis_id=analysis.id,
        completeness_score=85,
        sections={},
        recommendations=[],
    )
    db_session.add(first)
    db_session.flush()

    duplicate = ResumeQuality(
        resume_id=resume.id,
        analysis_id=analysis.id,
        completeness_score=90,
        sections={},
        recommendations=[],
    )

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(duplicate)
            db_session.flush()


def test_database_rejects_score_below_zero(db_session):
    resume, analysis = create_resume_analysis(db_session)

    invalid_record = ResumeQuality(
        resume_id=resume.id,
        analysis_id=analysis.id,
        completeness_score=-1,
        sections={},
        recommendations=[],
    )

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(invalid_record)
            db_session.flush()


def test_database_rejects_score_above_100(db_session):
    resume, analysis = create_resume_analysis(db_session)

    invalid_record = ResumeQuality(
        resume_id=resume.id,
        analysis_id=analysis.id,
        completeness_score=101,
        sections={},
        recommendations=[],
    )

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(invalid_record)
            db_session.flush()

def create_ai_feedback():
    return ResumeQualityAIFeedback(
        overall_feedback=(
            "Your resume demonstrates a good technical foundation "
            "with opportunities to improve project descriptions."
        ),
        strengths=[
            "Demonstrates practical technical skills."
        ],
        improvement_actions=[
            {
                "section": "projects",
                "priority": "high",
                "recommendation": (
                    "Include measurable outcomes in project descriptions."
                ),
                "reason": (
                    "Measurable outcomes help recruiters understand "
                    "your project impact."
                ),
                "example": "Describe an actual improvement you achieved.",
            }
        ],
    )


def test_save_ai_feedback_to_postgres(db_session):
    resume, analysis = create_resume_analysis(db_session)

    evaluation = create_evaluation(
        resume.id,
        analysis.id,
        score=85,
    )

    saved = save_quality_evaluation(db_session, evaluation)

    feedback = create_ai_feedback()

    result = update_resume_quality_ai_feedback(
        db_session,
        analysis.id,
        feedback,
        "completed",
    )

    db_session.commit()

    assert result is not None
    assert result.ai_feedback_status == "completed"
    assert result.ai_feedback["overall_feedback"] == (
        feedback.overall_feedback
    )
    assert result.completeness_score == 85


def test_save_failed_ai_feedback_status(db_session):
    resume, analysis = create_resume_analysis(db_session)

    evaluation = create_evaluation(
        resume.id,
        analysis.id,
        score=85,
    )

    save_quality_evaluation(db_session, evaluation)

    result = update_resume_quality_ai_feedback(
        db_session,
        analysis.id,
        None,
        "failed",
    )

    db_session.commit()

    assert result is not None
    assert result.ai_feedback is None
    assert result.ai_feedback_status == "failed"
    assert result.completeness_score == 85


def test_ai_feedback_update_preserves_deterministic_data(
    db_session,
):
    resume, analysis = create_resume_analysis(db_session)

    evaluation = create_evaluation(
        resume.id,
        analysis.id,
        score=85,
    )

    saved = save_quality_evaluation(db_session, evaluation)

    original_score = saved.completeness_score
    original_sections = saved.sections
    original_recommendations = saved.recommendations

    update_resume_quality_ai_feedback(
        db_session,
        analysis.id,
        create_ai_feedback(),
        "completed",
    )

    db_session.commit()

    result = get_quality_evaluation(db_session, analysis.id)

    assert result.completeness_score == original_score
    assert result.sections == original_sections
    assert result.recommendations == original_recommendations
    assert result.ai_feedback_status == "completed"
