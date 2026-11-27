
import logging
import uuid
from pathlib import Path

import fitz

from unstructured.partition.pdf import partition_pdf
from unstructured.partition.docx import partition_docx
from unstructured.partition.text import partition_text

logger = logging.getLogger(__name__)


def normalize_elements(elements, filename, page_number=None):
    """Convert Unstructured elements into DocMind evidence records."""

    results = []

    for index, element in enumerate(elements):
        metadata = {}

        if hasattr(element.metadata, "to_dict"):
            metadata = element.metadata.to_dict()

        coordinates = metadata.get("coordinates")

        if hasattr(coordinates, "to_dict"):
            coordinates = coordinates.to_dict()

        text = str(element).strip()

        if not text:
            continue

        results.append({
            "element_id": str(
                getattr(element, "id", None) or uuid.uuid4()
            ),
            "element_index": index,
            "element_type": getattr(
                element, "category", "Uncategorized"
            ),
            "text": text,
            "page_number": (
                metadata.get("page_number") or page_number
            ),
            "coordinates": coordinates,
            "source_filename": filename,
            "extraction_method": "unstructured"
        })

    return results


def extract_pdf_with_pymupdf(file_path):
    """
    Fallback for PDFs where Unstructured fast parsing
    returns no elements.

    Extract text page-by-page and pass it through
    Unstructured's text partitioner.
    """

    results = []

    with fitz.open(file_path) as pdf:
        for page_index, page in enumerate(pdf):
            page_number = page_index + 1

            page_text = page.get_text("text").strip()

            if not page_text:
                continue

            elements = partition_text(text=page_text)

            page_elements = normalize_elements(
                elements,
                file_path.name,
                page_number
            )

            for element in page_elements:
                element["extraction_method"] = (
                    "pymupdf_fallback"
                )

                results.append(element)

    return results


def parse_document(file_path: str | Path) -> list[dict]:

    file_path = Path(file_path)
    extension = file_path.suffix.lower()

    if not file_path.exists():
        raise FileNotFoundError(
            f"Document not found: {file_path}"
        )

    # ------------------------------------------
    # PDF PARSING
    # ------------------------------------------

    if extension == ".pdf":

        try:
            elements = partition_pdf(
                filename=str(file_path),
                strategy="fast"
            )

            results = normalize_elements(
                elements,
                file_path.name
            )

            if results:
                logger.info(
                    "Unstructured successfully extracted %s elements",
                    len(results)
                )
                return results

            logger.warning(
                "Unstructured returned no PDF elements. "
                "Trying PyMuPDF fallback."
            )

        except Exception:
            logger.exception(
                "Unstructured PDF parsing failed. "
                "Trying PyMuPDF fallback."
            )

        results = extract_pdf_with_pymupdf(file_path)

        if not results:
            raise ValueError(
                "No extractable text found in PDF. "
                "The document may be image-only or empty."
            )

        logger.info(
            "PyMuPDF fallback extracted %s elements",
            len(results)
        )

        return results

    # ------------------------------------------
    # DOCX PARSING
    # ------------------------------------------

    elif extension == ".docx":

        elements = partition_docx(
            filename=str(file_path)
        )

    # ------------------------------------------
    # TXT PARSING
    # ------------------------------------------

    elif extension == ".txt":

        elements = partition_text(
            filename=str(file_path)
        )

    else:
        raise ValueError(
            f"Unsupported document format: {extension}"
        )

    results = normalize_elements(
        elements,
        file_path.name
    )

    if not results:
        raise ValueError(
            "No readable content found in document."
        )

    return results
