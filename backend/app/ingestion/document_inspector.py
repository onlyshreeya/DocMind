
from pathlib import Path
import fitz
import zipfile


SUPPORTED_IMAGES = {
    ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"
}

SUPPORTED_DOCUMENTS = {
    ".pdf", ".docx", ".txt"
}


def inspect_document(file_path: str) -> dict:
    """
    Inspect a document and identify its type and extraction requirements.
    Does not perform OCR or modify the source document.
    """

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Document not found: {file_path}")

    extension = path.suffix.lower()

    if extension not in SUPPORTED_DOCUMENTS | SUPPORTED_IMAGES:
        raise ValueError(f"Unsupported document format: {extension}")

    result = {
        "filename": path.name,
        "file_path": str(path.resolve()),
        "file_type": extension.lstrip("."),
        "is_pdf": extension == ".pdf",
        "is_image": extension in SUPPORTED_IMAGES,
        "pages": [],
        "page_count": 0,
        "image_count": 0,
        "has_embedded_images": False,
        "requires_ocr": False,
        "extraction_routes": [],
    }

    if extension == ".pdf":
        with fitz.open(path) as pdf:
            result["page_count"] = len(pdf)

            for page_number, page in enumerate(pdf, start=1):
                text = page.get_text("text").strip()
                images = page.get_images(full=True)

                result["pages"].append({
                    "page_number": page_number,
                    "native_text_length": len(text),
                    "has_native_text": bool(text),
                    "image_count": len(images),
                    "has_embedded_images": bool(images),
                    "width": page.rect.width,
                    "height": page.rect.height,
                })

            result["image_count"] = sum(
                page["image_count"] for page in result["pages"]
            )

            result["has_embedded_images"] = any(
                page["has_embedded_images"]
                for page in result["pages"]
            )

    elif extension == ".docx":
        # DOCX files are ZIP archives. Embedded images are stored
        # inside the word/media directory.
        with zipfile.ZipFile(path, "r") as docx:
            embedded_images = [
                name
                for name in docx.namelist()
                if name.startswith("word/media/")
                and not name.endswith("/")
            ]

        result["page_count"] = 1
        result["image_count"] = len(embedded_images)
        result["has_embedded_images"] = bool(embedded_images)

        result["pages"].append({
            "page_number": None,
            "native_text_length": 0,
            "has_native_text": True,
            "image_count": len(embedded_images),
            "has_embedded_images": bool(embedded_images),
        })

    elif extension in SUPPORTED_IMAGES:
        result["page_count"] = 1
        result["image_count"] = 1
        result["has_embedded_images"] = True

        result["pages"].append({
            "page_number": 1,
            "native_text_length": 0,
            "has_native_text": False,
            "image_count": 1,
            "has_embedded_images": True,
        })

    else:
        # TXT files are handled by the existing native parser.
        result["page_count"] = 1

    result["requires_ocr"] = (
        result["is_image"]
        or result["has_embedded_images"]
        or any(
            not page["has_native_text"]
            for page in result["pages"]
        )
    )

    return result
