from datetime import datetime
from typing import Any
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column,relationship
from app.core.base import Base
from typing import TYPE_CHECKING
if TYPE_CHECKING:

    from app.models.resume import Resume
    from app.models.resume_quality import ResumeQuality
    from app.models.resume_ats_analysis import ResumeATSAnalysis 

class ResumeAnalysis(Base):
    __tablename__ = "resume_analyses"

    __table_args__ = (
        UniqueConstraint(
            "resume_id",
            "analysis_version",
            name="uq_resume_analyses_resume_version",
        ),
        CheckConstraint(
            "analysis_version >= 1",
            name="ck_resume_analyses_version_positive",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    resume_id: Mapped[int] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    analysis_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    analysis_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    model_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    resume: Mapped["Resume"] = relationship(
    back_populates="analyses",
)
    quality_evaluation: Mapped["ResumeQuality"] = relationship(
    back_populates="analysis",
    cascade="all, delete-orphan",
    uselist=False,
    )

    ats_evaluation: Mapped["ResumeATSAnalysis"] = relationship(
    "ResumeATSAnalysis",
    back_populates="analysis",
    cascade="all, delete-orphan",
    uselist=False,
)
   
