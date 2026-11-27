
import json
import logging
import zipfile
from pathlib import Path
from app.services.vector_store import index_chunks
import fitz

from app.ingestion.document_inspector import inspect_document
from app.ingestion.page_classifier import classify_document
from app.ingestion.parser import parse_document
from app.ingestion.ocr_service import extract_text_from_image
from app.ingestion.unified_document import build_unified_document
from app.ingestion.chunker import chunk_document


logger = logging.getLogger(__name__)

PROJECT_DIR = Path(__file__).resolve().parents[3]
STORAGE_DIR = PROJECT_DIR / "storage"
UPLOAD_DIR = STORAGE_DIR / "uploads"
PROCESSED_DIR = STORAGE_DIR / "processed"


def save_json(data: dict, output_path: Path):
    """Save pipeline output as formatted JSON."""

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)


def render_pdf_page(pdf_path: Path, page_number: int) -> Path:
    """Render one PDF page into an image for OCR."""

    temp_dir = PROCESSED_DIR / "ocr_temp"
    temp_dir.mkdir(parents=True, exist_ok=True)

    output_path = temp_dir / (
        f"{pdf_path.stem}_page_{page_number}.png"
    )

    with fitz.open(pdf_path) as pdf:
        page = pdf[page_number - 1]

        pixmap = page.get_pixmap(
            matrix=fitz.Matrix(2, 2),
            alpha=False,
        )

        pixmap.save(str(output_path))

    return output_path


def extract_docx_images(docx_path: Path, document_id: str) -> list[Path]:
    """Extract raster images embedded inside a DOCX archive."""

    output_dir = PROCESSED_DIR / "ocr_temp" / f"{document_id}_docx"
    output_dir.mkdir(parents=True, exist_ok=True)

    supported_extensions = {
        ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"
    }

    extracted_paths = []

    with zipfile.ZipFile(docx_path, "r") as docx:
        media_files = [
            name for name in docx.namelist()
            if name.startswith("word/media/")
            and not name.endswith("/")
        ]

        for index, member in enumerate(media_files, start=1):
            extension = Path(member).suffix.lower()

            if extension not in supported_extensions:
                logger.warning(
                    "Skipping unsupported DOCX media: %s",
                    member,
                )
                continue

            output_path = output_dir / f"image_{index}{extension}"

            with docx.open(member) as image_file:
                output_path.write_bytes(image_file.read())

            extracted_paths.append(output_path)

    return extracted_paths


def process_document_pipeline(
    document_id: str,
    file_path: str | None = None,
    progress_callback=None,
) -> dict:
    """
    Run the complete single-document ingestion pipeline.

    Stages:
        1. Document inspection
        2. Page classification
        3. Native text extraction
        4. OCR routing
        5. Unified evidence construction
        6. Parent-child chunking
        7. JSON persistence

    OCR failures are recorded explicitly. Native extraction
    and chunking can still complete for the available evidence.
    """

    if file_path is None:
        safe_document_id = Path(document_id).name

        if safe_document_id != document_id or not safe_document_id:
            raise ValueError("Invalid document ID.")

        matches = [
            path for path in UPLOAD_DIR.iterdir()
            if path.is_file() and path.stem == safe_document_id
        ]

        if not matches:
            raise FileNotFoundError(
                f"Uploaded document not found: {document_id}"
            )

        source_path = matches[0]

    else:
        source_path = Path(file_path)

    if not source_path.exists():
        raise FileNotFoundError(
            f"Document not found: {source_path}"
        )

    logger.info(
        "Starting DocMind pipeline for %s",
        document_id,
    )

    def report(stage, status, error=None):
        if progress_callback:
            progress_callback({"stage": stage, "status": status, "error": error})

    # ------------------------------------------
    # 1. DOCUMENT INSPECTION
    # ------------------------------------------

    report("inspection", "running")
    inspection = inspect_document(str(source_path))
    report("inspection", "completed")

    # ------------------------------------------
    # 2. PAGE CLASSIFICATION
    # ------------------------------------------

    report("extraction", "running")
    extraction_plan = classify_document(inspection)

    logger.info(
        "Extraction mode for %s: %s",
        document_id,
        extraction_plan["processing_mode"],
    )

    report("extraction", "completed")

    # ------------------------------------------
    # 3. NATIVE TEXT EXTRACTION
    # ------------------------------------------

    native_elements = []

    if not inspection["is_image"]:
        try:
            native_elements = parse_document(source_path)
        except Exception as error:
            has_ocr_pages = any(
                page["route"] == "ocr"
                for page in extraction_plan["pages"]
            )
            has_any_native_text = any(
                page.get("native_text_length", 0) > 0
                for page in inspection.get("pages", [])
            )

            if (
                inspection["is_pdf"]
                and has_ocr_pages
                and not has_any_native_text
            ):
                logger.warning(
                    "No native PDF text found for %s. "
                    "Continuing with OCR-only extraction: %s",
                    document_id,
                    error,
                )
                native_elements = []
            else:
                raise

    # ------------------------------------------
    # 4. OCR ROUTING
    # ------------------------------------------

    ocr_elements = []
    ocr_failures = []

    ocr_pages = [
        page
        for page in extraction_plan["pages"]
        if page["route"] == "ocr"
    ]

    for page_info in ocr_pages:

        page_number = page_info["page_number"]

        try:
            if inspection["is_image"]:
                image_source = source_path

            else:
                image_source = render_pdf_page(
                    source_path,
                    page_number,
                )

            ocr_result = extract_text_from_image(
                image_source=image_source,
                page_number=page_number,
            )

            for element in ocr_result["elements"]:
                element["page_number"] = page_number
                element["source_filename"] = source_path.name

                ocr_elements.append(element)

            logger.info(
                "OCR completed for %s, page %s",
                document_id,
                page_number,
            )

        except Exception as error:
            logger.exception(
                "OCR failed for %s, page %s",
                document_id,
                page_number,
            )

            ocr_failures.append({
                "page_number": page_number,
                "error": str(error),
            })

    # ------------------------------------------
    # 4B. DOCX EMBEDDED IMAGE OCR
    # ------------------------------------------

    docx_image_count = 0
    docx_images_skipped = 0

    if source_path.suffix.lower() == ".docx" and inspection.get(
        "has_embedded_images"
    ):
        try:
            docx_image_paths = extract_docx_images(
                source_path,
                document_id,
            )

            docx_image_count = len(docx_image_paths)

            for image_index, image_path in enumerate(
                docx_image_paths,
                start=1,
            ):
                try:
                    ocr_result = extract_text_from_image(
                        image_source=image_path,
                        page_number=None,
                    )

                    for element in ocr_result.get("elements", []):
                        element["page_number"] = None
                        element["source_filename"] = source_path.name
                        element["source_image"] = image_path.name
                        element["image_index"] = image_index

                        ocr_elements.append(element)

                    logger.info(
                        "DOCX image OCR completed: %s",
                        image_path.name,
                    )

                except Exception as error:
                    logger.exception(
                        "OCR failed for DOCX image %s",
                        image_path.name,
                    )

                    ocr_failures.append({
                        "page_number": None,
                        "source_image": image_path.name,
                        "error": str(error),
                    })

            docx_images_skipped = (
                inspection.get("image_count", 0) - docx_image_count
            )

            if docx_image_count:
                extraction_plan["processing_mode"] = (
                    "hybrid" if native_elements else "ocr"
                )

        except Exception as error:
            logger.exception(
                "Could not extract embedded DOCX images for %s",
                document_id,
            )

            ocr_failures.append({
                "page_number": None,
                "error": f"DOCX image extraction failed: {error}",
            })

    # ------------------------------------------
    # 5. UNIFIED DOCUMENT REPRESENTATION
    # ------------------------------------------

    report("normalization", "running")
    unified_document = build_unified_document(
        document_id=document_id,
        filename=source_path.name,
        native_elements=native_elements,
        ocr_elements=ocr_elements,
        inspection={
            **inspection,
            "extraction_plan": extraction_plan,
        },
    )

    unified_path = (
        PROCESSED_DIR / f"{document_id}_unified.json"
    )

    save_json(unified_document, unified_path)
    report("normalization", "completed")

    # ------------------------------------------
    # 6. PARENT-CHILD CHUNKING
    # ------------------------------------------

    report("chunking", "running")
    chunk_result = chunk_document(
        elements=unified_document["elements"],
        document_id=document_id,
    )

    chunk_path = (
        PROCESSED_DIR / f"{document_id}_chunks.json"
    )

    save_json(chunk_result, chunk_path)
    report("chunking", "completed")
    # ------------------------------------------
    # 6B. EMBEDDING AND VECTOR INDEXING
    # ------------------------------------------

    indexing_status = "success"
    indexed_chunk_count = 0
    indexing_error = None

    try:
        index_result = index_chunks(
            chunk_result["chunks"], progress_callback=report
        )

        indexed_chunk_count = len(chunk_result["chunks"])

        logger.info(
            "Indexed %s chunks for document %s",
            indexed_chunk_count,
            document_id,
        )

    except Exception as error:
        indexing_status = "failed"
        indexing_error = str(error)

        logger.exception(
            "Vector indexing failed for document %s",
            document_id,
        )

    if indexing_status == "failed":
        report("embedding", "failed", indexing_error)
        report("vector_indexing", "failed", indexing_error)

    graph_result = {"status": "not_run"}
    if indexing_status == "success":
        report("eacg_indexing", "running")
        try:
            from app.research_modules.eacg import process_document_graph
            graph_result = process_document_graph(document_id)
            report("eacg_indexing", "completed")
        except Exception as error:
            graph_result = {"status": "failed", "error": str(error)}
            report("eacg_indexing", "failed", str(error))

    # ------------------------------------------
    # 7. FINAL PROCESSING STATUS
    # ------------------------------------------

    if indexing_status == "failed":
        status = "index_failed"
    elif ocr_failures:
        status = "needs_ocr"
    elif ocr_pages and not ocr_elements:
        status = "needs_review"
    else:
        status = "processed"

    result = {
        "document_id": document_id,
        "filename": source_path.name,
        "status": status,
        "processing_mode": extraction_plan["processing_mode"],
        "native_element_count": len(native_elements),
        "ocr_element_count": len(ocr_elements),
        "docx_embedded_image_count": docx_image_count,
        "docx_images_skipped": docx_images_skipped,
        "ocr_failure_count": len(ocr_failures),
        "ocr_failures": ocr_failures,
        "unified_element_count": len(
            unified_document["elements"]
        ),
        "parent_count": chunk_result["parent_count"],
        "chunk_count": chunk_result["chunk_count"],
        "unified_output": str(unified_path),
        "chunk_output": str(chunk_path),
        "indexing_status": indexing_status,
        "indexed_chunk_count": indexed_chunk_count,
        "indexing_error": indexing_error,
        "graph_indexing": graph_result,
    }

    save_json(
        result,
        PROCESSED_DIR / f"{document_id}_pipeline.json",
    )

    logger.info(
        "Pipeline finished for %s with status %s",
        document_id,
        status,
    )

    return result
