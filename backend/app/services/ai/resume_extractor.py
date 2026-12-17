
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PdfReadError


def extract_resume_document(file_path: str) -> dict[str, Any]:
    """
    Extract resume text and PDF parsing diagnostics.
    """

    pdf_path = Path(file_path)

    if not pdf_path.is_file():
        raise FileNotFoundError("Resume PDF file not found.")

    try:
        reader = PdfReader(str(pdf_path), strict=False)

        if reader.is_encrypted:
            raise ValueError(
                "Encrypted PDF resumes are not supported."
            )

        total_pages = len(reader.pages)
        extracted_pages = []
        extraction_issues = []
        pages_with_text = 0

        for page_number, page in enumerate(
            reader.pages,
            start=1,
        ):
            try:
                page_text = page.extract_text() or ""

                if page_text.strip():
                    extracted_pages.append(page_text)
                    pages_with_text += 1
                else:
                    extraction_issues.append(
                        f"No readable text found on page {page_number}."
                    )

            except Exception:
                extraction_issues.append(
                    f"Unable to extract text from page {page_number}."
                )

        resume_text = "\n\n".join(extracted_pages).strip()

        if not resume_text:
            raise ValueError(
                "No readable text found in the PDF. "
                "The resume may be scanned or image-based."
            )

        return {
            "text": resume_text,
            "total_pages": total_pages,
            "pages_with_text": pages_with_text,
            "text_length": len(resume_text),
            "extraction_issues": extraction_issues,
        }

    except PdfReadError as exc:
        raise ValueError(
            "Unable to read the PDF. The file may be corrupted."
        ) from exc


def extract_resume_text(file_path: str) -> str:
    """
    Backward-compatible function for existing resume analysis.
    """

    document = extract_resume_document(file_path)

    return document["text"]
