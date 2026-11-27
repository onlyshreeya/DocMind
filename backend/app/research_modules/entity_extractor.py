import re
from uuid import uuid5, NAMESPACE_URL


PATTERNS = {
    "EMAIL": re.compile(
        r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
        re.IGNORECASE,
    ),
    "URL": re.compile(
        r"\b(?:https?://|www\.)[^\s<>]+",
        re.IGNORECASE,
    ),
    "MONEY": re.compile(
        r"(?<!\w)(?:INR|USD|EUR|GBP|Rs\.?|₹|\$|€|£)\s*"
        r"[\d,]+(?:\.\d{1,2})?"
        r"(?:\s*(?:/-|per month|monthly|annually))?"
        r"|\b[\d,]+(?:\.\d{1,2})?\s*(?:INR|USD|EUR|GBP)\b",
        re.IGNORECASE,
    ),
    "DATE": re.compile(
        r"\b(?:\d{1,2}(?:st|nd|rd|th)?[\s/-]+"
        r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|"
        r"May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|"
        r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
        r"[\s,-]+\d{2,4}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
        r"\d{4}-\d{2}-\d{2})\b",
        re.IGNORECASE,
    ),
    "PHONE": re.compile(
        r"(?<!\w)(?:\+?\d{1,3}[-.\s]?)?"
        r"(?:\d{5}[-.\s]?\d{5}|\d{3}[-.\s]?\d{3}[-.\s]?\d{4})"
        r"(?!\w)"
    ),
    "IDENTIFIER": re.compile(
        r"\b(?:ID|CIN|PAN|GSTIN|Aadhaar|Registration No\.?|"
        r"Employee Code|Reference No\.?)\s*[:#-]?\s*"
        r"[A-Z0-9/-]{4,}\b",
        re.IGNORECASE,
    ),
}


# Only meaningful organisation endings are accepted.
# Generic words such as "solutions" and "technologies" are excluded.
ORG_SUFFIX_PATTERN = (
    r"(?i:Pvt\.?\s+Ltd\.?|Private\s+Limited|"
    r"Limited|Ltd\.?|Inc\.?|LLC|LLP|Corporation|"
    r"University|Institute|Foundation|Hospital|Bank)"
)


def normalize_entity(entity_type: str, value: str) -> str:
    value = re.sub(r"\s+", " ", value.strip())
    value = value.strip(" \t\n\r.,;:()[]{}")

    if entity_type == "ORG":
        tokens = value.casefold().split()

        suffix_groups = [
            ("private", "limited"),
            ("pvt", "ltd"),
            ("pvt", "ltd."),
            ("limited",),
            ("ltd",),
            ("ltd.",),
            ("inc",),
            ("inc.",),
            ("llc",),
            ("llp",),
            ("corporation",),
        ]

        changed = True
        while changed and tokens:
            changed = False

            for suffix in suffix_groups:
                if len(tokens) >= len(suffix):
                    if tuple(tokens[-len(suffix):]) == suffix:
                        tokens = tokens[:-len(suffix)]
                        changed = True
                        break

        return " ".join(tokens)

    if entity_type == "MONEY":
        cleaned = value.casefold().replace(",", "")
        cleaned = cleaned.replace("/-", "")
        cleaned = re.sub(r"\s+", " ", cleaned)

        currency_map = {
            "₹": "inr",
            "rs": "inr",
            "rs.": "inr",
            "$": "usd",
            "€": "eur",
            "£": "gbp",
        }

        currency = None

        for symbol, code in currency_map.items():
            if symbol in cleaned:
                currency = code
                break

        for code in ("inr", "usd", "eur", "gbp"):
            if re.search(r"\b" + code + r"\b", cleaned):
                currency = code
                break

        number_match = re.search(r"\d+(?:\.\d{1,2})?", cleaned)

        if number_match and currency:
            return f"{currency}:{number_match.group(0)}"

    if entity_type == "EMAIL":
        return value.casefold()

    if entity_type == "PHONE":
        return re.sub(r"\D", "", value)

    if entity_type == "URL":
        return value.casefold().rstrip("/")

    return value.casefold()


def make_entity_id(entity_type: str, canonical_name: str) -> str:
    identity = f"{entity_type}:{canonical_name}"
    return str(uuid5(NAMESPACE_URL, identity))


def make_mention(entity_type, value, start, end):
    canonical = normalize_entity(entity_type, value)

    if not canonical:
        return None

    return {
        "entity_id": make_entity_id(entity_type, canonical),
        "entity_type": entity_type,
        "canonical_name": canonical,
        "display_name": value.strip(),
        "start_offset": start,
        "end_offset": end,
    }


def extract_regex_entities(text: str):
    if not text:
        return []

    mentions = []

    for entity_type, pattern in PATTERNS.items():
        for match in pattern.finditer(text):
            mention = make_mention(
                entity_type,
                match.group(0),
                match.start(),
                match.end(),
            )

            if mention:
                mentions.append(mention)

    return mentions


def extract_organization_entities(text: str):
    if not text:
        return []

    mentions = []

    # Organisation names must begin with capitalized name tokens.
    # The suffix itself is matched case-insensitively.
    pattern = re.compile(
        r"\b([A-Z][A-Za-z0-9&'.-]*"
        r"(?:\s+[A-Z][A-Za-z0-9&'.-]*){0,3})"
        r"\s+(" + ORG_SUFFIX_PATTERN + r")\b"
    )

    for match in pattern.finditer(text):
        name_part = match.group(1).strip()
        suffix = match.group(2).strip()

        cleaned_name = f"{name_part} {suffix}"

        mention = make_mention(
            "ORG",
            cleaned_name,
            match.start(),
            match.end(),
        )

        if mention:
            mentions.append(mention)

    return mentions


def extract_entities(text: str):
    mentions = extract_regex_entities(text)
    mentions.extend(extract_organization_entities(text))

    unique = {}

    for mention in mentions:
        key = (
            mention["entity_id"],
            mention["start_offset"],
            mention["end_offset"],
        )
        unique[key] = mention

    return sorted(
        unique.values(),
        key=lambda item: item["start_offset"],
    )
