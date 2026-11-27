import json
import re
from pathlib import Path
from collections import defaultdict

from app.services.graph_store import get_cross_document_entities
from app.research_modules.entity_extractor import extract_entities


PROJECT_DIR = Path(__file__).resolve().parents[3]
PROCESSED_DIR = PROJECT_DIR / "storage" / "processed"


def _source_name(document_id: str | None, fallback: str | None) -> str | None:
    try:
        documents = json.loads((PROJECT_DIR / "storage" / "documents.json").read_text(encoding="utf-8"))
        return next((item.get("filename") for item in documents if item.get("id") == document_id), fallback)
    except (OSError, json.JSONDecodeError):
        return fallback


def load_document_chunks(document_id: str) -> list[dict]:
    """Load and flatten child chunks from a processed document."""

    file_path = PROCESSED_DIR / f"{document_id}_chunks.json"

    if not file_path.exists():
        return []

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    chunks = []

    def walk(item):
        if isinstance(item, dict):
            if isinstance(item.get("text"), str) and item["text"].strip():
                chunks.append(item)

            for key, value in item.items():
                if key != "text":
                    walk(value)

        elif isinstance(item, list):
            for value in item:
                walk(value)

    walk(data)

    unique = {}
    for chunk in chunks:
        text = chunk.get("text", "").strip()
        metadata = chunk.get("metadata") or {}
        chunk_id = (
            chunk.get("chunk_id")
            or chunk.get("id")
            or metadata.get("chunk_id")
        )

        fingerprint = chunk_id or text.casefold()
        unique[fingerprint] = chunk

    return list(unique.values())


def extract_claims(text: str) -> list[dict]:
    """Extract comparable monetary and duration claims."""

    claims = []

    money_pattern = re.compile(
        r"\b(INR|Rs\.?|₹)\s*([\d,]+(?:\.\d+)?)",
        re.IGNORECASE,
    )

    duration_pattern = re.compile(
        r"\b(\d+(?:\.\d+)?)\s*(months?|years?|weeks?|days?)\b",
        re.IGNORECASE,
    )
    date_value = (
        r"(?:\d{1,2}(?:st|nd|rd|th)?[\s/-]+(?:Jan(?:uary)?|Feb(?:ruary)?|"
        r"Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|"
        r"Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)[\s,-]+\d{2,4}|"
        r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})"
    )
    labeled_date_pattern = re.compile(
        r"\b(start\s+date|joining\s+date|commencement\s+date|end\s+date|"
        r"completion\s+date|due\s+date|deadline)\s*[:\-]?\s*(" + date_value + r")",
        re.IGNORECASE,
    )
    for match in labeled_date_pattern.finditer(text):
        claims.append({
            "claim_type": "date:" + re.sub(r"\s+", "_", match.group(1).casefold()),
            "value": " ".join(match.group(2).casefold().split()),
            "display_value": match.group(2),
            "evidence": text[max(0, match.start() - 90):match.end() + 90].strip(),
        })

    for label, value in re.findall(
        r"(?im)^\s*(position|role|designation|employee\s+name|candidate\s+name|applicant\s+name)\s*:\s*(.*?)(?=\s+(?:start\s+date|duration|location|work\s+hours|monthly\s+stipend|internship\s+duration|department|project\s+assignment|date|company|organisation|organization)\s*:|\r?\n|$)",
        text,
    ):
        claims.append({
            "claim_type": re.sub(r"\s+", "_", label.casefold()),
            "value": " ".join(value.casefold().split()),
            "display_value": value.strip(),
            "evidence": text[max(0, text.casefold().find(value.casefold()) - 90):text.casefold().find(value.casefold()) + len(value) + 90].strip(),
        })

    for match in money_pattern.finditer(text):
        amount = float(match.group(2).replace(",", ""))
        context = text[max(0, match.start() - 90):match.end() + 90]
        context_lower = context.casefold()

        if "stipend" in context_lower:
            claim_type = "stipend"
        elif "salary" in context_lower or "wage" in context_lower:
            claim_type = "salary"
        elif "fee" in context_lower:
            claim_type = "fee"
        elif "budget" in context_lower or "cost" in context_lower:
            claim_type = "budget"
        else:
            claim_type = "unspecified_money"

        claims.append({
            "claim_type": claim_type,
            "value": amount,
            "display_value": match.group(0),
            "evidence": context.strip(),
        })

    for match in duration_pattern.finditer(text):
        value = float(match.group(1))
        unit = match.group(2).casefold()

        if unit.startswith("month"):
            normalized_value = value
            normalized_unit = "months"
        elif unit.startswith("year"):
            normalized_value = value * 12
            normalized_unit = "months"
        elif unit.startswith("week"):
            normalized_value = value * 7
            normalized_unit = "days"
        else:
            normalized_value = value
            normalized_unit = "days"

        context = text[max(0, match.start() - 90):match.end() + 90]

        claims.append({
            "claim_type": "duration",
            "value": normalized_value,
            "display_value": match.group(0),
            "normalized_unit": normalized_unit,
            "evidence": context.strip(),
        })

    return claims

def deduplicate_claims(claims: list[dict]) -> list[dict]:
    """Remove repeated claims from overlapping parent/child chunks."""

    unique_claims = {}

    for claim in claims:
        normalized_evidence = " ".join(
            claim.get("evidence", "").casefold().split()
        )

        key = (
            claim.get("document_id"),
            claim.get("claim_type"),
            claim.get("value"),
            claim.get("normalized_unit"),
            normalized_evidence,
        )

        if key not in unique_claims:
            unique_claims[key] = claim

    return list(unique_claims.values())

def detect_conflicts(min_documents: int = 2, evidence: list[dict] | None = None) -> dict:
    """
    Compare extracted claims across documents connected
    through shared EACG entities.
    """

    if evidence is not None:
        # Query-scoped CDCR: compare claims only in CBA-selected evidence.
        # This prevents unrelated indexed documents from creating conflicts.
        claims_by_attribute = defaultdict(list)
        for item in evidence:
            text = item.get("text", "")
            metadata = item.get("metadata") or {}
            spans = metadata.get("source_spans", [])
            if isinstance(spans, str):
                try:
                    spans = json.loads(spans)
                except json.JSONDecodeError:
                    spans = []
            span = spans[0] if isinstance(spans, list) and spans else {}
            filename = _source_name(metadata.get("document_id"), metadata.get("source_filename") or item.get("source_filename"))
            page = span.get("page_number") if isinstance(span, dict) else None
            orgs = {
                entity["canonical_name"] for entity in extract_entities(text)
                if entity.get("entity_type") == "ORG"
            }
            for match in re.finditer(r"(?im)^\s*(?:company|organisation|organization)\s*:\s*([^\r\n]+)", text):
                orgs.add(" ".join(match.group(1).casefold().split()))
            # Stipend values often occur in a different chunk from the company
            # heading. Collect document-level anchors from all selected CBA
            # passages, then apply them to each claim in that document.
            claims_by_attribute["__document_entities__"].append({
                "document_id": metadata.get("document_id"), "orgs": orgs,
            })
            for claim in extract_claims(text):
                if claim["claim_type"] == "unspecified_money":
                    continue
                claims_by_attribute[claim["claim_type"]].append({
                    **claim,
                    "document_id": metadata.get("document_id"),
                    "source_filename": filename,
                    "page_number": page,
                    "entity_names": sorted(orgs),
                    "document_type": metadata.get("section"),
                    "document_context": metadata.get("section") or filename,
                    "source_reliability": "primary_offer_or_agreement" if re.search(r"offer|letter|agreement", f"{filename or ''} {metadata.get('section') or ''} {text}", re.I) else "supporting_document",
                })
        document_orgs = defaultdict(set)
        for anchor in claims_by_attribute.pop("__document_entities__", []):
            document_orgs[anchor["document_id"]].update(anchor["orgs"])
        # Selected passages can contain a value without repeating the company
        # heading. Recover entity anchors from that selected document's own
        # processed chunks (anchors only; claim comparison remains CBA-scoped).
        scoped_document_ids = {
            claim.get("document_id")
            for claims in claims_by_attribute.values()
            for claim in claims
            if claim.get("document_id")
        }
        for document_id in scoped_document_ids:
            if document_orgs[document_id]:
                continue
            for source_chunk in load_document_chunks(document_id):
                source_text = source_chunk.get("text", "")
                document_orgs[document_id].update(
                    entity["canonical_name"]
                    for entity in extract_entities(source_text)
                    if entity.get("entity_type") == "ORG"
                )
                for match in re.finditer(r"(?im)^\s*(?:company|organisation|organization)\s*:\s*([^\r\n]+)", source_text):
                    document_orgs[document_id].add(" ".join(match.group(1).casefold().split()))
        for claims in claims_by_attribute.values():
            for claim in claims:
                if not claim["entity_names"]:
                    claim["entity_names"] = sorted(document_orgs[claim.get("document_id")])
        conflicts = []
        for attribute, claims in claims_by_attribute.items():
            pairs = []
            for i, left in enumerate(claims):
                for right in claims[i + 1:]:
                    if left.get("document_id") == right.get("document_id"):
                        continue
                    left_tokens = {token for name in left["entity_names"] for token in re.findall(r"[a-z0-9]+", name) if token not in {"pvt", "private", "ltd", "limited", "inc", "llc", "llp", "ops"}}
                    right_tokens = {token for name in right["entity_names"] for token in re.findall(r"[a-z0-9]+", name) if token not in {"pvt", "private", "ltd", "limited", "inc", "llc", "llp", "ops"}}
                    same_entity = bool(left_tokens & right_tokens)
                    # If neither passage identifies an organization, evidence
                    # may still describe the same queried subject; otherwise
                    # require a shared named organization.
                    if (same_entity or (not left["entity_names"] and not right["entity_names"])) and left["value"] != right["value"]:
                        pairs.extend((left, right))
            unique = {}
            for claim in pairs:
                unique[(claim["document_id"], claim["value"], claim["source_filename"])] = claim
            if len({claim["value"] for claim in unique.values()}) > 1:
                conflicts.append({
                    "entity_name": next((name for c in unique.values() for name in c["entity_names"]), None),
                    "claim_type": attribute,
                    "status": "potential_conflict",
                    "values": sorted({claim["value"] for claim in unique.values()}),
                    "evidence": list(unique.values()),
                    "document_ids": sorted({claim["document_id"] for claim in unique.values() if claim.get("document_id")}),
                })
        return {"conflict_count": len(conflicts), "entities_checked": 0, "conflicts": conflicts,
                "detection_method": "query_scoped_entity_anchored_claim_comparison"}

    connections = get_cross_document_entities(
        min_documents=min_documents
    )

    conflicts = []

    for connection in connections:
        entity_id = connection.get("entity_id")
        entity_name = connection.get("canonical_name")
        entity_type = connection.get("entity_type")
        document_ids = connection.get("document_ids", [])

        claims_by_type = defaultdict(list)

        for document_id in document_ids:
            chunks = load_document_chunks(document_id)

            for chunk in chunks:
                text = chunk.get("text", "")
                metadata = chunk.get("metadata") or {}

                for claim in extract_claims(text):
                    claims_by_type[claim["claim_type"]].append({
                        **claim,
                        "document_id": document_id,
                        "chunk_id": (
                            chunk.get("chunk_id")
                            or chunk.get("id")
                        ),
                        "page_start": metadata.get("page_start"),
                        "page_end": metadata.get("page_end"),
                        "section": metadata.get("section"),
                    })

        for claim_type, raw_claims in claims_by_type.items():
            claims = deduplicate_claims(raw_claims)
            values_by_document = defaultdict(set)

            for claim in claims:
                values_by_document[claim["document_id"]].add(
                    (
                        claim["value"],
                        claim.get("normalized_unit")
                    )
                )

            distinct_values = {
                value
                for document_values in values_by_document.values()
                for value in document_values
            }

            documents_with_claims = [
                doc_id
                for doc_id, values in values_by_document.items()
                if values
            ]

            if len(distinct_values) > 1 and len(documents_with_claims) >= 2:
                conflicts.append({
                    "entity_id": entity_id,
                    "entity_name": entity_name,
                    "entity_type": entity_type,
                    "claim_type": claim_type,
                    "status": "potential_conflict",
                    "values": [
                        {
                            "value": value,
                            "unit": unit,
                        }
                        for value, unit in sorted(
                            distinct_values,
                            key=lambda item: (
                                item[0],
                                item[1] or ""
                            )
                        )
                    ],
                    "evidence": claims,
                    "document_ids": documents_with_claims,
                })

    return {
        "conflict_count": len(conflicts),
        "entities_checked": len(connections),
        "conflicts": conflicts,
        "detection_method": "entity_anchored_claim_comparison",
    }
