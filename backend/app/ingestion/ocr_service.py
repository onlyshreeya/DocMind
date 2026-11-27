
from pathlib import Path
from threading import Lock
import json
import numpy as np

from app.ingestion.image_preprocessor import preprocess_image


_ocr_engine = None
_engine_lock = Lock()


def get_ocr_engine():
    """
    Lazily initialize PaddleOCR.

    The model is loaded only when OCR is actually required.
    """

    global _ocr_engine

    if _ocr_engine is not None:
        return _ocr_engine

    with _engine_lock:
        if _ocr_engine is None:
            try:
                from paddleocr import PaddleOCR
            except ImportError as error:
                raise RuntimeError(
                    "PaddleOCR is not installed. "
                    "Install paddlepaddle and paddleocr first."
                ) from error

            _ocr_engine = PaddleOCR(
                lang="en",
                device="cpu",
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            )

    return _ocr_engine


def _extract_result_data(result):
    if isinstance(result, dict):
        data = result
    else:
        data = getattr(result, "json", None)

        if callable(data):
            data = data()

        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                data = {}

        if not isinstance(data, dict):
            data = {}

    if isinstance(data.get("res"), dict):
        data = data["res"]

    return data


def _normalize_ocr_results(results) -> list[dict]:
    """
    Convert PaddleOCR output into DocMind's common OCR record format.
    """

    records = []

    for result in results or []:
        data = _extract_result_data(result)

        texts = data.get("rec_texts", [])
        scores = data.get("rec_scores", [])
        boxes = data.get("rec_polys")

        if boxes is None:
            boxes = data.get("dt_polys", [])

        for index, text in enumerate(texts):
            text = str(text).strip()

            if not text:
                continue

            score = (
                float(scores[index])
                if index < len(scores)
                else None
            )

            box = (
                boxes[index].tolist()
                if boxes is not None and index < len(boxes)
                else None
            )

            records.append({
                "text": text,
                "confidence": score,
                "coordinates": box,
                "extraction_method": "paddleocr",
                "element_type": "OCRText",
            })

    return records


def extract_text_from_image(
    image_source,
    page_number: int | None = None,
    preprocess: bool = True,
) -> dict:
    """
    Run PaddleOCR on an image and return normalized text evidence.
    """

    if isinstance(image_source, (str, Path)):
        image_path = Path(image_source)

        if not image_path.exists():
            raise FileNotFoundError(
                f"Image not found: {image_source}"
            )

    image = (
        preprocess_image(image_source)
        if preprocess
        else image_source
    )

    engine = get_ocr_engine()

    try:
        results = engine.predict(input=image)
        records = _normalize_ocr_results(results)

    except Exception as error:
        raise RuntimeError(
            f"PaddleOCR extraction failed: {error}"
        ) from error

    full_text = "\n".join(
        record["text"] for record in records
    )

    confidence_values = [
        record["confidence"]
        for record in records
        if record["confidence"] is not None
    ]

    average_confidence = (
        sum(confidence_values) / len(confidence_values)
        if confidence_values
        else None
    )

    return {
        "page_number": page_number,
        "text": full_text,
        "elements": records,
        "element_count": len(records),
        "character_count": len(full_text),
        "average_confidence": average_confidence,
        "extraction_method": "paddleocr",
        "status": (
            "success" if full_text.strip()
            else "no_text_detected"
        ),
    }
