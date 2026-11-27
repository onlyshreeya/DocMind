
import re
from difflib import SequenceMatcher


def normalize_text(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def validate_extraction(
    elements: list[dict],
    minimum_confidence: float = 0.60,
) -> dict:
    """
    Evaluate extraction quality and flag suspicious OCR output.

    Confidence is a diagnostic signal, not a guarantee of correctness.
    """

    valid_elements = []
    flagged_elements = []

    for element in elements:
        text = str(element.get("text", "")).strip()

        if not text:
            continue

        confidence = element.get("confidence")
        issues = []

        if confidence is not None and confidence < minimum_confidence:
            issues.append("low_confidence")

        if len(text) >= 8:
            letters = sum(char.isalpha() for char in text)

            if letters / len(text) < 0.20:
                issues.append("unusual_character_distribution")

        if re.search(r"(.)\1{7,}", text):
            issues.append("repeated_character_sequence")

        checked_element = {
            **element,
            "validation_status": (
                "flagged" if issues else "accepted"
            ),
            "validation_issues": issues,
        }

        if issues:
            flagged_elements.append(checked_element)
        else:
            valid_elements.append(checked_element)

    confidence_values = [
        element["confidence"]
        for element in elements
        if element.get("confidence") is not None
    ]

    average_confidence = (
        sum(confidence_values) / len(confidence_values)
        if confidence_values
        else None
    )

    return {
        "total_elements": len(elements),
        "accepted_elements": len(valid_elements),
        "flagged_elements": len(flagged_elements),
        "average_confidence": average_confidence,
        "accepted": valid_elements,
        "flagged": flagged_elements,
        "status": (
            "needs_review" if flagged_elements
            else "passed"
        ),
    }


def find_duplicate_text(
    first_text: str,
    second_text: str,
    threshold: float = 0.92,
) -> bool:
    """
    Compare native and OCR text to help prevent duplicate indexing.
    """

    first = normalize_text(first_text)
    second = normalize_text(second_text)

    if not first or not second:
        return False

    if first == second:
        return True

    return (
        SequenceMatcher(None, first, second).ratio()
        >= threshold
    )
