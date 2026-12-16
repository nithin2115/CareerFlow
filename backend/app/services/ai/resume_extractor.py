from pathlib import Path
from pypdf import PdfReader
from pypdf.errors import PdfReadError

def extract_resume_text(file_path: str) -> str:
    """
    Extract readable text from a stored PDF resume.
    """
    pdf_path = Path(file_path)
    
    # 1. Check whether the PDF exists
    if not pdf_path.is_file():
        raise FileNotFoundError("Resume PDF file not found.")

    try:
        # 2. Open PDF
        reader = PdfReader(str(pdf_path), strict=False)

        # 3. Reject encrypted PDFs
        if reader.is_encrypted:
            raise ValueError(
                "Encrypted PDF resumes are not supported."
            )

        # 4. Extract text from every page
        extracted_pages = []

        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text()

            if page_text:
                extracted_pages.append(page_text)

        # 5. Combine extracted text
        resume_text = "\n\n".join(extracted_pages).strip()

        # 6. Check whether readable text exists
        if not resume_text:
            raise ValueError(
                "No readable text found in the PDF. "
                "The resume may be scanned or image-based."
            )

        return resume_text

    except PdfReadError as exc:
        raise ValueError(
            "Unable to read the PDF. The file may be corrupted."
        ) from exc
