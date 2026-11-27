
def classify_page(page_info: dict) -> dict:
    """
    Route pages based on native text availability.
    Prefer native extraction when sufficient text exists.
    """

    text_length = page_info.get("native_text_length", 0)
    has_images = page_info.get("has_embedded_images", False)

    if text_length >= 30:
        route = "native"
        strategy = "native"
        reason = "Usable native PDF text detected."

    elif has_images:
        route = "ocr"
        strategy = "ocr"
        reason = "Insufficient native text; visual content requires OCR."

    else:
        route = "native"
        strategy = "native"
        reason = "No visual content requiring OCR was detected."

    return {
        "page_number": page_info.get("page_number"),
        "route": route,
        "extraction_strategy": strategy,
        "reason": reason,
        "native_text_length": text_length,
        "has_native_text": text_length > 0,
        "has_images": has_images,
    }


def classify_document(inspection: dict) -> dict:
    """
    Classify document pages and generate an extraction plan.
    """

    if inspection["is_image"]:
        pages = [{
            "page_number": 1,
            "route": "ocr",
            "extraction_strategy": "ocr",
            "reason": "Uploaded file is an image.",
            "native_text_length": 0,
            "has_native_text": False,
            "has_images": True,
        }]

    elif inspection["is_pdf"]:
        pages = [
            classify_page(page)
            for page in inspection["pages"]
        ]

    else:
        pages = [{
            "page_number": None,
            "route": "native",
            "extraction_strategy": "native",
            "reason": "Document uses a native text parser.",
            "native_text_length": 0,
            "has_native_text": True,
            "has_images": False,
        }]

    native_count = sum(
        page["route"] == "native" for page in pages
    )

    ocr_count = sum(
        page["route"] == "ocr" for page in pages
    )

    return {
        "filename": inspection["filename"],
        "total_pages": len(pages),
        "native_pages": native_count,
        "ocr_pages": ocr_count,
        "hybrid_pages": 0,
        "pages": pages,
        "processing_mode": (
            "hybrid" if native_count and ocr_count
            else "ocr" if ocr_count
            else "native"
        ),
    }
