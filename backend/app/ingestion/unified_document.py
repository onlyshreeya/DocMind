
from datetime import datetime, timezone
from uuid import uuid4

from app.ingestion.extraction_validator import (
    find_duplicate_text,
    validate_extraction,
)


def create_unified_element(
    text: str,
    document_id: str,
    page_number: int | None,
    extraction_method: str,
    element_type: str = "Text",
    coordinates=None,
    confidence=None,
    source_element_id=None,
    source_filename=None,
    source_image=None,
    image_index=None,
) -> dict:
    """
    Create a consistent evidence element from any extraction route.
    """

    return {
        "element_id": str(uuid4()),
        "document_id": document_id,
        "page_number": page_number,
        "text": text.strip(),
        "element_type": element_type,
        "extraction_method": extraction_method,
        "coordinates": coordinates,
        "confidence": confidence,
        "source_element_id": source_element_id,
        "source_filename": source_filename,
        "source_image": source_image,
        "image_index": image_index,
    }


def build_unified_document(
    document_id: str,
    filename: str,
    native_elements: list[dict] | None = None,
    ocr_elements: list[dict] | None = None,
    inspection: dict | None = None,
) -> dict:
    """
    Merge native and OCR extraction into one document representation.

    Native and OCR elements retain their original provenance.
    Duplicate OCR text is skipped when it matches native evidence.
    """

    native_elements = native_elements or []
    ocr_elements = ocr_elements or []

    unified_elements = []

    native_by_page = {}

    for element in native_elements:
        page = element.get("page_number")
        native_by_page.setdefault(page, []).append(element)

    # Add native extraction first.
    for element in native_elements:
        text = str(element.get("text", "")).strip()

        if not text:
            continue

        unified_elements.append(
            create_unified_element(
                text=text,
                document_id=document_id,
                page_number=element.get("page_number"),
                extraction_method=element.get(
                    "extraction_method", "native"
                ),
                element_type=element.get(
                    "element_type", "Text"
                ),
                coordinates=element.get("coordinates"),
                confidence=element.get("confidence"),
                source_element_id=element.get("element_id"),
                source_filename=element.get("source_filename") or filename,
                source_image=element.get("source_image"),
                image_index=element.get("image_index"),
            )
        )

    duplicate_count = 0

    # Add OCR evidence, avoiding duplicate text from the same page.
    for element in ocr_elements:
        text = str(element.get("text", "")).strip()

        if not text:
            continue

        page = element.get("page_number")

        existing_elements = native_by_page.get(page, [])

        duplicate = any(
            find_duplicate_text(
                text,
                str(existing.get("text", "")),
            )
            for existing in existing_elements
        )

        if duplicate:
            duplicate_count += 1
            continue

        unified_elements.append(
            create_unified_element(
                text=text,
                document_id=document_id,
                page_number=page,
                extraction_method=element.get(
                    "extraction_method", "paddleocr"
                ),
                element_type=element.get(
                    "element_type", "OCRText"
                ),
                coordinates=element.get("coordinates"),
                confidence=element.get("confidence"),
                source_element_id=element.get("element_id"),
                source_filename=element.get("source_filename") or filename,
                source_image=element.get("source_image"),
                image_index=element.get("image_index"),
            )
        )

    validation = validate_extraction(unified_elements)

    return {
        "document_id": document_id,
        "filename": filename,
        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "inspection": inspection or {},
        "extraction_summary": {
            "native_element_count": len(native_elements),
            "ocr_element_count": len(ocr_elements),
            "unified_element_count": len(unified_elements),
            "duplicate_ocr_elements_skipped": duplicate_count,
            "validation_status": validation["status"],
            "average_confidence": validation[
                "average_confidence"
            ],
        },
        "elements": unified_elements,
        "validation": validation,
        "status": "extracted",
    }
