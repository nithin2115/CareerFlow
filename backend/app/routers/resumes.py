from datetime import datetime
from pathlib import Path
from uuid import uuid4
from fastapi import (
    APIRouter,
    Depends,
    File,
    UploadFile,
    HTTPException,
)
import logging

from app.schemas.resume_job_match import (
    ResumeJobMatchResponse,
    SemanticMatchingResult,
)

from app.services.ai.resume_job_semantic_match import (
    generate_semantic_resume_job_matches,
)

logger = logging.getLogger(__name__)
from app.models.resume_ats_analysis import ResumeATSAnalysis
from app.models.resume_quality import ResumeQuality
from app.models.resume_comparison import ResumeComparison

from app.schemas.resume_comparison import (
    ResumeComparisonResponse,
    ResumeComparisonHistoryItem,
)

from app.services.ai.resume_comparison_service import (
    compare_resume_analyses,
)

from app.services.ai.resume_comparison_ai import (
    generate_resume_comparison_summary,
)

from app.services.ai.resume_comparison_service_DB import (
    save_resume_comparison,
    update_resume_comparison_ai_summary,
    get_resume_comparison_by_id,
    get_resume_comparison_history,
)
import os

from sqlalchemy import select

from app.models.job_requirement_analysis import JobRequirementAnalysis
from app.models.resume_job_match import ResumeJobMatch
from app.schemas.resume_job_match import ResumeJobMatchResponse

from app.services.ai.resume_job_match_engine import (
    calculate_resume_job_match,
)
from app.services.ai.resume_job_match_ai import (
    generate_resume_job_match_explanation,
)
from app.services.ai.resume_job_match_service_DB import (
    save_resume_job_match,
)
from fastapi import Request
from app.services.ai.resume_quality_ai import (
    generate_resume_quality_feedback,
)
from app.services.ai.resume_quality_service_DB import (
    get_quality_evaluation,
)
from app.schemas.resume_quality import ResumeQualityCheckResponse
from app.services.ai.resume_quality_evaluator import evaluate_resume_quality
from app.services.ai.resume_quality_service_DB import save_quality_evaluation , update_resume_quality_ai_feedback
from math import ceil
from fastapi.responses import FileResponse
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from app.core.auth import require_role
from app.core.company_auth import authorize_company_access
from app.core.database import get_db
from app.models.candidate_profile import CandidateProfile
from app.models.user import User, UserRole
from app.models.resume import Resume
from app.models.applications import Application
from app.models.jobs import Job
from app.models.recruiter_company import CompanyMembershipRole
from app.schemas.resume import ResumeResponse
from app.schemas.ai_resume import ResumeAnalysis
from app.services.ai.resume_extractor import (
    extract_resume_text,
    extract_resume_document,
)
from app.services.ai.resume_ats_ai import (
    generate_resume_ats_feedback,
)

from app.services.ai.resume_ats_evaluator import (
    evaluate_resume_ats,
)

from app.services.ai.resume_ats_service_DB import (
    save_ats_evaluation,
    get_ats_evaluation,
    update_ats_ai_feedback,
)
from app.models.jobs import JobStatus
from app.schemas.resume_tailoring import (ResumeTailoringResponse,ResumeTailoringHistoryItem)
from app.services.ai.resume_tailoring_ai import (generate_resume_tailoring_suggestions)
from app.services.ai.resume_tailoring_service_DB import (save_resume_tailoring,get_resume_tailoring_history)
from app.schemas.resume_ats import ResumeATSAnalysisResponse
from app.services.ai.resume_analyzer import analyze_resume
from sqlalchemy.exc import SQLAlchemyError
from app.core.config import GROQ_MODEL
from app.models.resume_analysis import ResumeAnalysis as ResumeAnalysisRecord
from app.schemas.ai_resume import ResumeAnalysisDetailResponse,ResumeAnalysisHistoryItem,ResumeAnalysisHistoryResponse
router = APIRouter(
    prefix="/resumes",
    tags=["Resumes"],
)
# Resume upload configuration
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
CHUNK_SIZE = 64 * 1024  # 64 KB
ALLOWED_EXTENSION = ".pdf"
ALLOWED_CONTENT_TYPE = "application/pdf"
PDF_SIGNATURE = b"%PDF-"

@router.post("", response_model=ResumeResponse, status_code=201)
def upload_resume(
    file: UploadFile = File(...),
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    # 1. Validate filename and extension
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Filename is required.",
        )

    extension = Path(file.filename).suffix.lower()

    if extension != ALLOWED_EXTENSION:
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed.",
        )

    # 2. Validate declared content type
    if file.content_type != ALLOWED_CONTENT_TYPE:
        raise HTTPException(
            status_code=400,
            detail="Invalid file content type. Upload a PDF file.",
        )

    # 3. Verify candidate profile before saving the file
    candidate_profile = db.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == current_user.id
        )
    )

    if candidate_profile is None:
        raise HTTPException(
            status_code=404,
            detail="Candidate profile not found.",
        )

    # 4. Prepare storage directory and unique filename
    storage_dir = Path("storage") / "resumes"
    storage_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid4()}.pdf"
    file_path = storage_dir / stored_filename
    total_size = 0
    header = b""
    file_saved = False

    try:
        # 5. Read and save file in chunks
        with file_path.open("wb") as buffer:

            while True:
                chunk = file.file.read(CHUNK_SIZE)

                if not chunk:
                    break

                total_size += len(chunk)

                # Reject files exceeding 5 MB
                if total_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="Resume file must not exceed 5 MB.",
                    )

                # Collect enough bytes to validate PDF signature
                if len(header) < len(PDF_SIGNATURE):
                    required_bytes = len(PDF_SIGNATURE) - len(header)
                    header += chunk[:required_bytes]

                buffer.write(chunk)

        # 6. Reject empty files
        if total_size == 0:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is empty.",
            )

        # 7. Validate actual PDF signature
        if not header.startswith(PDF_SIGNATURE):
            raise HTTPException(
                status_code=400,
                detail="Invalid PDF file. Please upload a valid PDF.",
            )

        file_saved = True

        # 8. Create database record
        resume = Resume(
            candidate_profile_id=candidate_profile.id,
            original_filename=Path(file.filename).name,
            file_path=str(file_path),
            file_type=ALLOWED_CONTENT_TYPE,
            file_size=total_size,
            version=1,
            is_active=True,
        )

        db.add(resume)
        db.commit()
        db.refresh(resume)

        return resume

    except HTTPException:
        # Remove partially uploaded or rejected file
        if file_path.exists():
            file_path.unlink()

        raise

    except Exception as exc:
        # Roll back database transaction
        db.rollback()

        # Remove stored file if database operation fails
        if file_path.exists():
            file_path.unlink()

        raise HTTPException(
            status_code=500,
            detail="Unable to upload resume. Please try again.",
        ) from exc

    finally:
        file.file.close()


@router.get("", response_model=list[ResumeResponse])
def list_resumes(
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    candidate_profile = db.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == current_user.id
        )
    )

    if candidate_profile is None:
        raise HTTPException(
            status_code=404,
            detail="Candidate profile not found.",
        )

    resumes = db.scalars(
        select(Resume).where(
            Resume.candidate_profile_id == candidate_profile.id
        )
    ).all()

    return resumes

# get specific resume 
@router.get("/{resume_id}", response_model=ResumeResponse)
def get_resume(
    resume_id: int,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    candidate_profile = db.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == current_user.id
        )
    )

    if candidate_profile is None:
        raise HTTPException(
            status_code=404,
            detail="Candidate profile not found.",
        )

    resume = db.scalar(
        select(Resume).where(
            Resume.id == resume_id,
            Resume.candidate_profile_id == candidate_profile.id,
        )
    )

    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="Resume not found.",
        )

    return resume

#Analysis the resume and get the resume
@router.post("/{resume_id}/analyze", response_model=ResumeAnalysis)
async def analyze_candidate_resume(
    resume_id: int,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    """
    Analyze an uploaded candidate resume using Groq AI
    and save the analysis history in PostgreSQL.
    """

    # 1. Find the candidate profile
    candidate_profile = db.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == current_user.id
        )
    )

    if candidate_profile is None:
        raise HTTPException(
            status_code=404,
            detail="Candidate profile not found."
        )

    # 2. Verify resume ownership
    resume = db.scalar(
        select(Resume).where(
            Resume.id == resume_id,
            Resume.candidate_profile_id == candidate_profile.id,
        )
    )

    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="Resume not found."
        )

    # 3. Verify the stored PDF exists
    file_path = Path(resume.file_path)

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Stored resume file not found."
        )

    # 4. Extract text from PDF
    try:
        resume_text = extract_resume_text(str(file_path))

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc)
        ) from exc

    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to read the stored resume."
        ) from exc

    # 5. Get the reusable Groq client
    groq_client = getattr(
        request.app.state,
        "groq_client",
        None
    )

    if groq_client is None:
        raise HTTPException(
            status_code=503,
            detail="AI service is currently unavailable."
        )

    # 6. Analyze resume using Groq
    try:
        analysis = await analyze_resume(
            client=groq_client,
            resume_text=resume_text
        )

    except (RuntimeError, ValueError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Resume AI analysis failed. Please try again."
        ) from exc

    # 7. Lock the parent resume row.
    # This prevents concurrent requests from assigning
    # the same analysis version to this resume.
    try:
        locked_resume = db.scalar(
            select(Resume)
            .where(
                Resume.id == resume_id,
                Resume.candidate_profile_id == candidate_profile.id,
            )
            .with_for_update()
        )

        if locked_resume is None:
            raise HTTPException(
                status_code=404,
                detail="Resume not found."
            )

        # 8. Find the latest analysis version
        latest_version = db.scalar(
            select(func.max(ResumeAnalysisRecord.analysis_version))
            .where(
                ResumeAnalysisRecord.resume_id == resume_id
            )
        )

        next_version = (latest_version or 0) + 1

        # 9. Convert Pydantic response into JSON-compatible data
        analysis_data = analysis.model_dump(mode="json")

        # 10. Create the database record
        analysis_record = ResumeAnalysisRecord(
            resume_id=resume_id,
            analysis_version=next_version,
            analysis_data=analysis_data,
            model_name=GROQ_MODEL,
        )

        db.add(analysis_record)

        # 11. Save to PostgreSQL
        db.commit()

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to save resume analysis. Please try again."
        ) from exc

    # 12. Preserve the existing API response format
    return analysis

@router.get("/{resume_id}/analyses",response_model=ResumeAnalysisHistoryResponse)
def get_resume_analysis_history(
    resume_id: int,
    page: int = 1,
    page_size: int = 10,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    """
    Retrieve paginated analysis history for the authenticated candidate.
    """

    # 1. Validate pagination parameters
    if page < 1:
        raise HTTPException(
            status_code=422,
            detail="Page must be greater than or equal to 1.",
        )

    if page_size < 1 or page_size > 100:
        raise HTTPException(
            status_code=422,
            detail="Page size must be between 1 and 100.",
        )

    try:
        # 2. Find candidate profile
        candidate_profile = db.scalar(
            select(CandidateProfile).where(
                CandidateProfile.user_id == current_user.id
            )
        )

        if candidate_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Candidate profile not found.",
            )

        # 3. Verify resume ownership
        resume = db.scalar(
            select(Resume.id).where(
                Resume.id == resume_id,
                Resume.candidate_profile_id == candidate_profile.id,
            )
        )

        if resume is None:
            raise HTTPException(
                status_code=404,
                detail="Resume not found.",
            )

        # 4. Count total analysis records
        total = db.scalar(
            select(func.count(ResumeAnalysisRecord.id)).where(
                ResumeAnalysisRecord.resume_id == resume_id
            )
        ) or 0

        # 5. Calculate pagination
        total_pages = ceil(total / page_size)
        offset = (page - 1) * page_size

        # 6. Retrieve metadata only (exclude JSONB analysis_data)
        statement = (
            select(
                ResumeAnalysisRecord.id,
                ResumeAnalysisRecord.resume_id,
                ResumeAnalysisRecord.analysis_version,
                ResumeAnalysisRecord.model_name,
                ResumeAnalysisRecord.created_at,
            )
            .where(
                ResumeAnalysisRecord.resume_id == resume_id
            )
            .order_by(
                ResumeAnalysisRecord.analysis_version.desc(),
                ResumeAnalysisRecord.id.desc(),
            )
            .offset(offset)
            .limit(page_size)
        )

        records = db.execute(statement).mappings().all()

        # 7. Build response
        return ResumeAnalysisHistoryResponse(
            items=[
                ResumeAnalysisHistoryItem.model_validate(record)
                for record in records
            ],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve resume analysis history.",
        ) from exc

    # retrieve detail info
@router.get("/{resume_id}/analyses/{analysis_id}",response_model=ResumeAnalysisDetailResponse)
def get_resume_analysis_detail(
    resume_id: int,
    analysis_id: int,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    """
    Retrieve a specific resume analysis version
    belonging to the authenticated candidate.
    """

    try:
        # 1. Find the candidate profile
        candidate_profile = db.scalar(
            select(CandidateProfile).where(
                CandidateProfile.user_id == current_user.id
            )
        )

        if candidate_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Candidate profile not found.",
            )

        # 2. Verify resume ownership
        resume = db.scalar(
            select(Resume.id).where(
                Resume.id == resume_id,
                Resume.candidate_profile_id == candidate_profile.id,
            )
        )

        if resume is None:
            raise HTTPException(
                status_code=404,
                detail="Resume not found.",
            )

        # 3. Retrieve the requested analysis
        # Verify both resume_id and analysis_id together.
        analysis_record = db.scalar(
            select(ResumeAnalysisRecord).where(
                ResumeAnalysisRecord.id == analysis_id,
                ResumeAnalysisRecord.resume_id == resume_id,
            )
        )

        if analysis_record is None:
            raise HTTPException(
                status_code=404,
                detail="Resume analysis not found.",
            )

        # 4. Return complete analysis details
        return ResumeAnalysisDetailResponse.model_validate(
            analysis_record,
            from_attributes=True,
        )

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve resume analysis details.",
        ) from exc

#quality check


@router.post(
    "/{resume_id}/quality-check",
    response_model=ResumeQualityCheckResponse,
)
async def check_resume_quality(
    resume_id: int,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    """
    Evaluate and save the completeness and quality
    of the latest AI-analyzed resume.
    """

    try:
        # 1. Retrieve the authenticated candidate's profile
        candidate_profile = db.scalar(
            select(CandidateProfile).where(
                CandidateProfile.user_id == current_user.id
            )
        )

        if candidate_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Candidate profile not found.",
            )

        # 2. Verify resume ownership
        resume = db.scalar(
            select(Resume).where(
                Resume.id == resume_id,
                Resume.candidate_profile_id == candidate_profile.id,
            )
        )

        if resume is None:
            raise HTTPException(
                status_code=404,
                detail="Resume not found.",
            )

        # 3. Retrieve the latest saved AI analysis
        latest_analysis = db.scalar(
            select(ResumeAnalysisRecord)
            .where(
                ResumeAnalysisRecord.resume_id == resume_id
            )
            .order_by(
                ResumeAnalysisRecord.analysis_version.desc(),
                ResumeAnalysisRecord.id.desc(),
            )
            .limit(1)
        )

        if latest_analysis is None:
            raise HTTPException(
                status_code=409,
                detail="Analyze the resume before running quality evaluation.",
            )

        # 4. Determine fresher status
        is_fresher = not candidate_profile.experience

        # 5. Evaluate resume completeness
        evaluation = evaluate_resume_quality(
            resume_id=resume.id,
            analysis_id=latest_analysis.id,
            analysis_data=latest_analysis.analysis_data,
            is_fresher=is_fresher,
        )

        # 6. Persist deterministic evaluation
        save_quality_evaluation(
            db=db,
            evaluation=evaluation,
        )

        # 7. Commit deterministic evaluation first
        db.commit()

        # 8. Retrieve reusable Groq client
        groq_client = getattr(
            request.app.state,
            "groq_client",
            None,
        )

        if groq_client is None:
            update_resume_quality_ai_feedback(
                db=db,
                analysis_id=latest_analysis.id,
                feedback=None,
                status="failed",
            )
            db.commit()

            saved_evaluation = get_quality_evaluation(
                db,
                latest_analysis.id,
            )

            if saved_evaluation is None:
                raise RuntimeError(
                    "Unable to retrieve saved quality evaluation."
                )

            return ResumeQualityCheckResponse(
                resume_id=saved_evaluation.resume_id,
                analysis_id=saved_evaluation.analysis_id,
                completeness_score=saved_evaluation.completeness_score,
                sections=saved_evaluation.sections,
                recommendations=saved_evaluation.recommendations,
                ai_feedback=saved_evaluation.ai_feedback,
                ai_feedback_status=saved_evaluation.ai_feedback_status,
                evaluated_at=saved_evaluation.evaluated_at,
            )

        # 9. Generate and persist AI feedback
        try:
            feedback = await generate_resume_quality_feedback(
                client=groq_client,
                analysis_data=latest_analysis.analysis_data,
                evaluation_data=evaluation.model_dump(
                    mode="json"
                ),
            )

            update_resume_quality_ai_feedback(
                db=db,
                analysis_id=latest_analysis.id,
                feedback=feedback,
                status="completed",
            )

            db.commit()

            return evaluation.model_copy(
                update={
                    "ai_feedback": feedback,
                    "ai_feedback_status": "completed",
                }
            )

        except SQLAlchemyError:
            db.rollback()
            raise

        except RuntimeError:
            db.rollback()

            update_resume_quality_ai_feedback(
                db=db,
                analysis_id=latest_analysis.id,
                feedback=None,
                status="failed",
            )

            db.commit()

            # Retrieve the persisted record so previous
            # successful AI feedback is preserved in response.
            saved_evaluation = get_quality_evaluation(
                db,
                latest_analysis.id,
            )

            if saved_evaluation is None:
                raise RuntimeError(
                    "Unable to retrieve saved quality evaluation."
                )

            return ResumeQualityCheckResponse(
                resume_id=saved_evaluation.resume_id,
                analysis_id=saved_evaluation.analysis_id,
                completeness_score=saved_evaluation.completeness_score,
                sections=saved_evaluation.sections,
                recommendations=saved_evaluation.recommendations,
                ai_feedback=saved_evaluation.ai_feedback,
                ai_feedback_status=saved_evaluation.ai_feedback_status,
                evaluated_at=saved_evaluation.evaluated_at,
            )

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to save resume quality evaluation.",
        ) from exc

    except (ValueError, TypeError) as exc:
        db.rollback()

        raise HTTPException(
            status_code=422,
            detail="Unable to evaluate the resume data.",
        ) from exc

@router.post(
    "/{resume_id}/ats-check",
    response_model=ResumeATSAnalysisResponse,
)
async def check_resume_ats(
    resume_id: int,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    """
    Evaluate ATS readiness using deterministic Python rules,
    persist the result, and generate optional Groq feedback.
    """

    try:
        # 1. Retrieve authenticated candidate profile.
        candidate_profile = db.scalar(
            select(CandidateProfile).where(
                CandidateProfile.user_id == current_user.id
            )
        )

        if candidate_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Candidate profile not found.",
            )

        # 2. Verify resume ownership.
        resume = db.scalar(
            select(Resume).where(
                Resume.id == resume_id,
                Resume.candidate_profile_id == candidate_profile.id,
            )
        )

        if resume is None:
            raise HTTPException(
                status_code=404,
                detail="Resume not found.",
            )

        # 3. Retrieve latest saved resume analysis.
        latest_analysis = db.scalar(
            select(ResumeAnalysisRecord)
            .where(
                ResumeAnalysisRecord.resume_id == resume_id
            )
            .order_by(
                ResumeAnalysisRecord.analysis_version.desc(),
                ResumeAnalysisRecord.id.desc(),
            )
            .limit(1)
        )

        if latest_analysis is None:
            raise HTTPException(
                status_code=409,
                detail="Analyze the resume before running ATS evaluation.",
            )

        # 4. Verify original PDF exists.
        file_path = Path(resume.file_path)

        if not file_path.is_file():
            raise HTTPException(
                status_code=404,
                detail="Stored resume file not found.",
            )

        # 5. Extract PDF text and parsing diagnostics.
        try:
            extraction_data = extract_resume_document(
                str(file_path)
            )

        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail=str(exc),
            ) from exc

        except OSError as exc:
            raise HTTPException(
                status_code=500,
                detail="Unable to read the stored resume.",
            ) from exc

        resume_text = extraction_data["text"]
        analysis_data = latest_analysis.analysis_data

        # 6. Determine fresher status.
        # Experience in either the saved resume analysis or
        # candidate profile means the candidate is experienced.
        resume_experience = analysis_data.get(
            "work_experience",
            [],
        ) or []

        profile_experience = candidate_profile.experience or []

        is_fresher = not (
            resume_experience or profile_experience
        )

        # 7. Run deterministic ATS evaluation.
        evaluation = evaluate_resume_ats(
            resume_id=resume.id,
            analysis_id=latest_analysis.id,
            resume_text=resume_text,
            extraction_data=extraction_data,
            analysis_data=analysis_data,
            is_fresher=is_fresher,
        )

        # 8. Save deterministic ATS result first.
        save_ats_evaluation(
            db=db,
            evaluation=evaluation,
        )

        db.commit()

        # 9. Retrieve reusable Groq client.
        groq_client = getattr(
            request.app.state,
            "groq_client",
            None,
        )

        # 10. Return deterministic result if Groq is unavailable.
        if groq_client is None:
            update_ats_ai_feedback(
                db=db,
                analysis_id=latest_analysis.id,
                feedback=None,
                status="failed",
            )

            db.commit()

            saved_evaluation = get_ats_evaluation(
                db=db,
                analysis_id=latest_analysis.id,
            )

            if saved_evaluation is None:
                raise RuntimeError(
                    "Unable to retrieve saved ATS evaluation."
                )

            return ResumeATSAnalysisResponse.model_validate(
                saved_evaluation,
                from_attributes=True,
            )

        # 11. Generate contextual ATS feedback.
        try:
            feedback = await generate_resume_ats_feedback(
                client=groq_client,
                analysis_data=analysis_data,
                evaluation_data=evaluation.model_dump(
                    mode="json"
                ),
            )

            feedback_data = feedback.model_dump(
                mode="json"
            )

            # 12. Persist successful AI feedback.
            update_ats_ai_feedback(
                db=db,
                analysis_id=latest_analysis.id,
                feedback=feedback_data,
                status="completed",
            )

            db.commit()

            return evaluation.model_copy(
                update={
                    "ai_feedback": feedback_data,
                    "ai_feedback_status": "completed",
                }
            )

        except SQLAlchemyError:
            db.rollback()
            raise

        except RuntimeError:
            db.rollback()

            # Preserve previous successful feedback on retry failure.
            update_ats_ai_feedback(
                db=db,
                analysis_id=latest_analysis.id,
                feedback=None,
                status="failed",
            )

            db.commit()

            saved_evaluation = get_ats_evaluation(
                db=db,
                analysis_id=latest_analysis.id,
            )

            if saved_evaluation is None:
                raise RuntimeError(
                    "Unable to retrieve saved ATS evaluation."
                )

            return ResumeATSAnalysisResponse.model_validate(
                saved_evaluation,
                from_attributes=True,
            )

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to save ATS evaluation.",
        ) from exc

    except (ValueError, TypeError) as exc:
        db.rollback()

        raise HTTPException(
            status_code=422,
            detail="Unable to evaluate resume ATS readiness.",
        ) from exc

# job matching 
@router.post("/{resume_id}/tailor/{job_id}",response_model=ResumeTailoringResponse,status_code=201)
async def tailor_resume_for_job(
    resume_id: int,
    job_id: int,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    """
    Generate and persist job-specific resume-tailoring suggestions.
    """

    try:
        # 1. Verify candidate profile.
        candidate_profile = db.scalar(
            select(CandidateProfile).where(
                CandidateProfile.user_id == current_user.id
            )
        )

        if candidate_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Candidate profile not found.",
            )

        # 2. Verify resume ownership.
        resume = db.scalar(
            select(Resume).where(
                Resume.id == resume_id,
                Resume.candidate_profile_id == candidate_profile.id,
            )
        )

        if resume is None:
            raise HTTPException(
                status_code=404,
                detail="Resume not found.",
            )

        # 3. Verify that the selected job is published.
        job = db.scalar(
            select(Job).where(
                Job.id == job_id,
                Job.status == JobStatus.PUBLISHED,
            )
        )

        if job is None:
            raise HTTPException(
                status_code=404,
                detail="Published job not found.",
            )

        # 4. Retrieve the latest saved resume analysis.
        latest_analysis = db.scalar(
            select(ResumeAnalysisRecord)
            .where(
                ResumeAnalysisRecord.resume_id == resume_id
            )
            .order_by(
                ResumeAnalysisRecord.analysis_version.desc(),
                ResumeAnalysisRecord.id.desc(),
            )
            .limit(1)
        )

        if latest_analysis is None:
            raise HTTPException(
                status_code=409,
                detail="Analyze the resume before tailoring it.",
            )

        # 5. Retrieve the reusable Groq client.
        groq_client = getattr(
            request.app.state,
            "groq_client",
            None,
        )

        if groq_client is None:
            raise HTTPException(
                status_code=503,
                detail="AI service is currently unavailable.",
            )

        # 6. Prepare job information.
        job_data = {
            "title": job.title,
            "description": job.description,
            "responsibilities": job.responsibilities,
            "required_skills": job.required_skills,
            "experience_min_years": job.experience_min_years,
            "experience_max_years": job.experience_max_years,
        }

        # 7. Generate tailoring suggestions.
        tailoring_result = await generate_resume_tailoring_suggestions(
            client=groq_client,
            analysis_data=latest_analysis.analysis_data,
            job_data=job_data,
        )

        # 8. Save the generated result.
        tailoring_record = save_resume_tailoring(
            db=db,
            resume_id=resume.id,
            job_id=job.id,
            analysis_id=latest_analysis.id,
            tailoring_result=tailoring_result,
            model_name=GROQ_MODEL,
        )

        # 9. Commit the transaction.
        db.commit()
        db.refresh(tailoring_record)

        return tailoring_record

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to save resume-tailoring results.",
        ) from exc

    except (RuntimeError, ValueError) as exc:
        db.rollback()

        raise HTTPException(
            status_code=502,
            detail="Resume-tailoring AI generation failed.",
        ) from exc


# job history 

@router.get("/{resume_id}/tailoring-history",response_model=list[ResumeTailoringHistoryItem])
def get_resume_tailoring_history_endpoint(
    resume_id: int,
    page: int = 1,
    page_size: int = 10,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    """
    Retrieve previous job-specific tailoring results
    belonging to the authenticated candidate.
    """

    # 1. Validate pagination.
    if page < 1:
        raise HTTPException(
            status_code=422,
            detail="Page must be greater than or equal to 1.",
        )

    if page_size < 1 or page_size > 100:
        raise HTTPException(
            status_code=422,
            detail="Page size must be between 1 and 100.",
        )

    try:
        # 2. Find candidate profile.
        candidate_profile = db.scalar(
            select(CandidateProfile).where(
                CandidateProfile.user_id == current_user.id
            )
        )

        if candidate_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Candidate profile not found.",
            )

        # 3. Verify resume ownership.
        resume = db.scalar(
            select(Resume.id).where(
                Resume.id == resume_id,
                Resume.candidate_profile_id == candidate_profile.id,
            )
        )

        if resume is None:
            raise HTTPException(
                status_code=404,
                detail="Resume not found.",
            )

        # 4. Retrieve tailoring history.
        records = get_resume_tailoring_history(
            db=db,
            resume_id=resume_id,
            page=page,
            page_size=page_size,
        )

        # 5. Return history metadata.
        return [
            ResumeTailoringHistoryItem.model_validate(
                record,
                from_attributes=True,
            )
            for record in records
        ]

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve resume-tailoring history.",
        ) from exc



@router.post(
    "/compare/{old_resume_id}/{new_resume_id}",
    response_model=ResumeComparisonResponse,
    status_code=201,
)
async def compare_uploaded_resumes(
    old_resume_id: int,
    new_resume_id: int,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    """
    Compare two uploaded resumes belonging to the authenticated
    candidate, including deterministic differences and optional
    Groq-generated improvement feedback.
    """

    try:
        # 1. Retrieve candidate profile.
        candidate_profile = db.scalar(
            select(CandidateProfile).where(
                CandidateProfile.user_id == current_user.id
            )
        )

        if candidate_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Candidate profile not found.",
            )

        # 2. Validate resume IDs.
        if old_resume_id == new_resume_id:
            raise HTTPException(
                status_code=422,
                detail="Select two different resumes to compare.",
            )

        # 3. Retrieve both resumes with ownership validation.
        resumes = db.scalars(
            select(Resume).where(
                Resume.id.in_([old_resume_id, new_resume_id]),
                Resume.candidate_profile_id == candidate_profile.id,
            )
        ).all()

        resume_map = {resume.id: resume for resume in resumes}

        old_resume = resume_map.get(old_resume_id)
        new_resume = resume_map.get(new_resume_id)

        if old_resume is None or new_resume is None:
            raise HTTPException(
                status_code=404,
                detail="One or both resumes were not found.",
            )

        # 4. Retrieve the latest analysis for each resume.
        old_analysis = db.scalar(
            select(ResumeAnalysisRecord)
            .where(
                ResumeAnalysisRecord.resume_id == old_resume_id
            )
            .order_by(
                ResumeAnalysisRecord.analysis_version.desc(),
                ResumeAnalysisRecord.id.desc(),
            )
            .limit(1)
        )

        new_analysis = db.scalar(
            select(ResumeAnalysisRecord)
            .where(
                ResumeAnalysisRecord.resume_id == new_resume_id
            )
            .order_by(
                ResumeAnalysisRecord.analysis_version.desc(),
                ResumeAnalysisRecord.id.desc(),
            )
            .limit(1)
        )

        if old_analysis is None or new_analysis is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Analyze both resumes before comparing them."
                ),
            )

        # 5. Retrieve evaluations belonging to these exact analyses.
        old_ats = db.scalar(
            select(ResumeATSAnalysis).where(
                ResumeATSAnalysis.analysis_id == old_analysis.id
            )
        )

        new_ats = db.scalar(
            select(ResumeATSAnalysis).where(
                ResumeATSAnalysis.analysis_id == new_analysis.id
            )
        )

        old_quality = db.scalar(
            select(ResumeQuality).where(
                ResumeQuality.analysis_id == old_analysis.id
            )
        )

        new_quality = db.scalar(
            select(ResumeQuality).where(
                ResumeQuality.analysis_id == new_analysis.id
            )
        )

        # 6. Calculate deterministic comparison.
        comparison_result = compare_resume_analyses(
            old_analysis=old_analysis,
            new_analysis=new_analysis,
            old_ats_evaluation=old_ats,
            new_ats_evaluation=new_ats,
            old_quality_evaluation=old_quality,
            new_quality_evaluation=new_quality,
            comparison_type="different_resumes",
        )

        # 7. Generate optional AI summary.
        groq_client = getattr(
            request.app.state,
            "groq_client",
            None,
        )

        ai_summary = None
        ai_status = "failed"
        model_name = None

        if groq_client is not None:
            try:
                ai_summary = (
                    await generate_resume_comparison_summary(
                        client=groq_client,
                        comparison_result=comparison_result,
                    )
                )

                ai_status = "completed"
                model_name = GROQ_MODEL

            except (RuntimeError, ValueError):
                # Keep the deterministic comparison if AI fails.
                ai_status = "failed"

        # 8. Persist comparison.
        comparison_record = save_resume_comparison(
            db=db,
            comparison_result=comparison_result,
            ai_summary=ai_summary,
            ai_summary_status=ai_status,
            model_name=model_name,
        )

        # 9. Commit the saved comparison.
        db.commit()
        db.refresh(comparison_record)

        return ResumeComparisonResponse.model_validate(
            comparison_record,
            from_attributes=True,
        )

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to save resume comparison.",
        ) from exc

    except (ValueError, TypeError) as exc:
        db.rollback()

        raise HTTPException(
            status_code=422,
            detail="Unable to compare the supplied resume data.",
        ) from exc


@router.post(
    "/compare-analyses/{old_analysis_id}/{new_analysis_id}",
    response_model=ResumeComparisonResponse,
    status_code=201,
)
async def compare_historical_resume_analyses(
    old_analysis_id: int,
    new_analysis_id: int,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    """
    Compare two historical analysis versions of the same resume.
    """

    try:
        # 1. Validate candidate profile.
        candidate_profile = db.scalar(
            select(CandidateProfile).where(
                CandidateProfile.user_id == current_user.id
            )
        )

        if candidate_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Candidate profile not found.",
            )

        # 2. Validate analysis IDs.
        if old_analysis_id == new_analysis_id:
            raise HTTPException(
                status_code=422,
                detail="Select two different analysis versions.",
            )

        # 3. Retrieve both analysis records.
        analyses = db.scalars(
            select(ResumeAnalysisRecord).where(
                ResumeAnalysisRecord.id.in_(
                    [old_analysis_id, new_analysis_id]
                )
            )
        ).all()

        analysis_map = {
            analysis.id: analysis
            for analysis in analyses
        }

        old_analysis = analysis_map.get(old_analysis_id)
        new_analysis = analysis_map.get(new_analysis_id)

        if old_analysis is None or new_analysis is None:
            raise HTTPException(
                status_code=404,
                detail="One or both analysis records were not found.",
            )

        # 4. Ensure both analyses belong to the same resume.
        if old_analysis.resume_id != new_analysis.resume_id:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Historical analyses must belong to the same resume."
                ),
            )

        # 5. Validate resume ownership.
        resume = db.scalar(
            select(Resume).where(
                Resume.id == old_analysis.resume_id,
                Resume.candidate_profile_id == candidate_profile.id,
            )
        )

        if resume is None:
            raise HTTPException(
                status_code=404,
                detail="Resume not found.",
            )

        # 6. Retrieve evaluations for the exact analysis versions.
        old_ats = db.scalar(
            select(ResumeATSAnalysis).where(
                ResumeATSAnalysis.analysis_id == old_analysis.id
            )
        )

        new_ats = db.scalar(
            select(ResumeATSAnalysis).where(
                ResumeATSAnalysis.analysis_id == new_analysis.id
            )
        )

        old_quality = db.scalar(
            select(ResumeQuality).where(
                ResumeQuality.analysis_id == old_analysis.id
            )
        )

        new_quality = db.scalar(
            select(ResumeQuality).where(
                ResumeQuality.analysis_id == new_analysis.id
            )
        )

        # 7. Calculate deterministic comparison.
        comparison_result = compare_resume_analyses(
            old_analysis=old_analysis,
            new_analysis=new_analysis,
            old_ats_evaluation=old_ats,
            new_ats_evaluation=new_ats,
            old_quality_evaluation=old_quality,
            new_quality_evaluation=new_quality,
            comparison_type="historical_analyses",
        )

        # 8. Generate optional AI summary.
        groq_client = getattr(
            request.app.state,
            "groq_client",
            None,
        )

        ai_summary = None
        ai_status = "failed"
        model_name = None

        if groq_client is not None:
            try:
                ai_summary = (
                    await generate_resume_comparison_summary(
                        client=groq_client,
                        comparison_result=comparison_result,
                    )
                )

                ai_status = "completed"
                model_name = GROQ_MODEL

            except (RuntimeError, ValueError):
                # Preserve deterministic comparison if AI fails.
                ai_status = "failed"

        # 9. Save comparison.
        comparison_record = save_resume_comparison(
            db=db,
            comparison_result=comparison_result,
            ai_summary=ai_summary,
            ai_summary_status=ai_status,
            model_name=model_name,
        )

        db.commit()
        db.refresh(comparison_record)

        return ResumeComparisonResponse.model_validate(
            comparison_record,
            from_attributes=True,
        )

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to save historical comparison.",
        ) from exc

    except (ValueError, TypeError) as exc:
        db.rollback()

        raise HTTPException(
            status_code=422,
            detail="Unable to compare the supplied analysis data.",
        ) from exc

@router.get(
    "/{resume_id}/comparison-history",
    response_model=list[ResumeComparisonHistoryItem],
)
def get_resume_comparison_history_endpoint(
    resume_id: int,
    page: int = 1,
    page_size: int = 10,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    """
    Retrieve paginated comparison history for a candidate's resume.
    """

    try:
        # 1. Validate pagination.
        if page < 1 or page_size < 1 or page_size > 100:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Page must be at least 1 and page_size "
                    "must be between 1 and 100."
                ),
            )

        # 2. Retrieve candidate profile.
        candidate_profile = db.scalar(
            select(CandidateProfile).where(
                CandidateProfile.user_id == current_user.id
            )
        )

        if candidate_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Candidate profile not found.",
            )

        # 3. Validate resume ownership.
        resume = db.scalar(
            select(Resume).where(
                Resume.id == resume_id,
                Resume.candidate_profile_id == candidate_profile.id,
            )
        )

        if resume is None:
            raise HTTPException(
                status_code=404,
                detail="Resume not found.",
            )

        # 4. Retrieve comparison history.
        comparisons = get_resume_comparison_history(
            db=db,
            resume_id=resume_id,
            page=page,
            page_size=page_size,
        )

        return [
            ResumeComparisonHistoryItem.model_validate(
                comparison,
                from_attributes=True,
            )
            for comparison in comparisons
        ]

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve comparison history.",
        ) from exc


@router.get(
    "/{resume_id}/comparisons/{comparison_id}",
    response_model=ResumeComparisonResponse,
)
def get_resume_comparison_detail(
    resume_id: int,
    comparison_id: int,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    """
    Retrieve complete details of a saved resume comparison.
    """

    try:
        # 1. Retrieve candidate profile.
        candidate_profile = db.scalar(
            select(CandidateProfile).where(
                CandidateProfile.user_id == current_user.id
            )
        )

        if candidate_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Candidate profile not found.",
            )

        # 2. Validate resume ownership.
        resume = db.scalar(
            select(Resume).where(
                Resume.id == resume_id,
                Resume.candidate_profile_id == candidate_profile.id,
            )
        )

        if resume is None:
            raise HTTPException(
                status_code=404,
                detail="Resume not found.",
            )

        # 3. Retrieve comparison record.
        comparison = get_resume_comparison_by_id(
            db=db,
            comparison_id=comparison_id,
        )

        if comparison is None:
            raise HTTPException(
                status_code=404,
                detail="Resume comparison not found.",
            )

        # 4. Verify this resume belongs to the comparison.
        if resume_id not in (
            comparison.old_resume_id,
            comparison.new_resume_id,
        ):
            raise HTTPException(
                status_code=404,
                detail="Comparison does not belong to this resume.",
            )

        # 5. Return complete comparison.
        return ResumeComparisonResponse.model_validate(
            comparison,
            from_attributes=True,
        )

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve resume comparison.",
        ) from exc

# job matching engine


@router.post(
    "/{resume_id}/match/{job_id}",
    response_model=ResumeJobMatchResponse,
    status_code=201,
)
async def match_resume_with_job(
    resume_id: int,
    job_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
):
    """
    Compare a candidate's saved resume analysis with
    the latest structured requirements of a published job.

    Deterministic matching calculates the score.
    Semantic matching identifies contextual skill equivalents.
    AI explanation provides additional insights.
    """

    try:
        # 1. Retrieve candidate profile.
        candidate_profile = db.scalar(
            select(CandidateProfile).where(
                CandidateProfile.user_id == current_user.id
            )
        )

        if candidate_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Candidate profile not found.",
            )

        # 2. Verify resume ownership.
        resume = db.scalar(
            select(Resume).where(
                Resume.id == resume_id,
                Resume.candidate_profile_id == candidate_profile.id,
            )
        )

        if resume is None:
            raise HTTPException(
                status_code=404,
                detail="Resume not found.",
            )

        # 3. Verify that the job is published.
        job = db.scalar(
            select(Job).where(
                Job.id == job_id,
                Job.status == JobStatus.PUBLISHED,
            )
        )

        if job is None:
            raise HTTPException(
                status_code=404,
                detail="Published job not found.",
            )

        # 4. Retrieve the latest resume analysis.
        resume_analysis = db.scalar(
            select(ResumeAnalysisRecord)
            .where(
                ResumeAnalysisRecord.resume_id == resume_id
            )
            .order_by(
                ResumeAnalysisRecord.analysis_version.desc(),
                ResumeAnalysisRecord.id.desc(),
            )
            .limit(1)
        )

        if resume_analysis is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Resume analysis is not available. "
                    "Analyze your resume before matching it with a job."
                ),
            )

        # 5. Retrieve the latest job requirement analysis.
        job_requirement_analysis = db.scalar(
            select(JobRequirementAnalysis)
            .where(
                JobRequirementAnalysis.job_id == job_id
            )
            .order_by(
                JobRequirementAnalysis.analysis_version.desc(),
                JobRequirementAnalysis.id.desc(),
            )
            .limit(1)
        )

        if job_requirement_analysis is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Job requirements have not been analyzed yet. "
                    "Please try again after the recruiter completes "
                    "job requirement analysis."
                ),
            )

        # 6. Calculate deterministic matching result.
        match_result = calculate_resume_job_match(
            analysis_data=resume_analysis.analysis_data,
            requirement_data=(
                job_requirement_analysis.requirement_data
            ),
        )

        match_result_data = match_result.model_dump(
            mode="json"
        )

        # 7. Retrieve the shared Groq client.
        groq_client = getattr(
            request.app.state,
            "groq_client",
            None,
        )

        # 8. Generate optional semantic matching results.
        semantic_matching_status = "skipped"
        semantic_matches_data = []

        if groq_client is not None:
            try:
                semantic_matches = (
                    await generate_semantic_resume_job_matches(
                        client=groq_client,
                        analysis_data=resume_analysis.analysis_data,
                        requirement_data=(
                            job_requirement_analysis.requirement_data
                        ),
                    )
                )

                semantic_matches_data = [
                    item.model_dump(mode="json")
                    for item in semantic_matches
                ]

                semantic_matching_status = "completed"

            except Exception:
                # Semantic matching must never change or destroy
                # the deterministic matching result.
                logger.exception(
                    "Semantic resume-job matching failed."
                )
                semantic_matching_status = "failed"
                semantic_matches_data = []

        # Validate and construct the semantic response.
        semantic_matching = SemanticMatchingResult(
            status=semantic_matching_status,
            matches=semantic_matches_data,
        )

        match_result_data["semantic_matching"] = (
            semantic_matching.model_dump(mode="json")
        )

        # 9. Generate optional AI explanation independently.
        ai_explanation_data = None
        ai_explanation_status = "skipped"

        if groq_client is not None:
            try:
                ai_explanation = (
                    await generate_resume_job_match_explanation(
                        client=groq_client,
                        match_result=match_result_data,
                    )
                )

                ai_explanation_data = ai_explanation.model_dump(
                    mode="json"
                )

                ai_explanation_status = "completed"

            except Exception:
                logger.exception(
                    "Resume-job match AI explanation failed."
                )
                ai_explanation_status = "failed"
        # Debug: Check semantic result before database save.
        '''logger.info("Semantic matching before DB save: %s",match_result_data.get("semantic_matching"))'''
        
        # 10. Persist the matching result.
        record = save_resume_job_match(
            db=db,
            resume_id=resume_id,
            job_id=job_id,
            analysis_id=resume_analysis.id,
            job_requirement_analysis_id=(
                job_requirement_analysis.id
            ),
            match_result=match_result_data,
            ai_explanation=ai_explanation_data,
            ai_explanation_status=ai_explanation_status,
            model_name=(
                GROQ_MODEL
                if (
                    semantic_matching_status == "completed"
                    or ai_explanation_status == "completed"
                )
                else None
            ),
        )

        db.commit()
        db.refresh(record)

        # Debug: Check semantic result after database refresh.
        '''logger.info(
            "Semantic matching after DB refresh: %s",
            record.match_result.get("semantic_matching"),
        )'''

        return record

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise

# Delete the resume 
@router.delete("/{resume_id}", status_code=204)
def delete_resume(
    resume_id: int,
    current_user: User = Depends(
        require_role(UserRole.CANDIDATE)
    ),
    db: Session = Depends(get_db),
):
    # 1. Find the candidate profile
    candidate_profile = db.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == current_user.id
        )
    )

    if candidate_profile is None:
        raise HTTPException(
            status_code=404,
            detail="Candidate profile not found.")

    # 2. Verify that the resume belongs to this candidate )
    resume = db.scalar(
        select(Resume).where(
            Resume.id == resume_id,
            Resume.candidate_profile_id == candidate_profile.id,
        )
    )
    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="Resume not found.",
        )

    file_path = Path(resume.file_path)

    try:
        if file_path.exists():
            file_path.unlink()

    except OSError:
        raise HTTPException(
            status_code=500,
            detail="Unable to delete resume file.",
        )

    db.delete(resume)
    db.commit()

    return

# Download a resume submitted with an application
@router.get("/applications/{application_id}/download")
def download_application_resume(
    application_id: int,
    current_user: User = Depends(
        require_role(UserRole.RECRUITER)
    ),
    db: Session = Depends(get_db),
):
    statement = (
        select(Application, Job, Resume)
        .join(Job, Application.job_id == Job.id)
        .join(Resume, Application.resume_id == Resume.id)
        .where(Application.id == application_id)
    )

    result = db.execute(statement).first()

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found.",
        )

    application, job, resume = result

    authorize_company_access(
        db=db,
        current_user=current_user,
        company_id=job.company_id,
        allowed_roles={
            CompanyMembershipRole.COMPANY_ADMIN,
            CompanyMembershipRole.RECRUITER,
        },
    )

    file_path = Path(resume.file_path)

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Resume file not found.",
        )

    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=resume.original_filename,
    )
