"""
Domain-specific configuration.

This is the core of DocMind's differentiation: legal, medical, and academic
documents need different chunking strategies and different generation
behavior. Adding a new domain = adding one entry here.
"""

from enum import Enum
from dataclasses import dataclass
from typing import List


class Domain(str, Enum):
    LEGAL = "legal"
    MEDICAL = "medical"
    ACADEMIC = "academic"
    GENERAL = "general"


@dataclass
class ChunkingConfig:
    target_chunk_size: int
    chunk_overlap: int
    split_priority: List[str]


@dataclass
class DomainProfile:
    domain: Domain
    chunking: ChunkingConfig
    system_prompt: str
    answer_guardrails: str


DOMAIN_PROFILES = {
    Domain.LEGAL: DomainProfile(
        domain=Domain.LEGAL,
        chunking=ChunkingConfig(
            target_chunk_size=800,
            chunk_overlap=150,
            split_priority=[
                r"\n(?=Section\s+\d+)",
                r"\n(?=Clause\s+\d+)",
                r"\n(?=\d+\.\d+\s)",
                r"\n\n",
                r"\. ",
            ],
        ),
        system_prompt=(
            "You are a legal document assistant. Answer strictly using the "
            "provided excerpts. When precision matters, reference the "
            "clause/section number the document itself uses (not an internal "
            "excerpt label). Never paraphrase an obligation, deadline, or "
            "condition in a way that changes its meaning. If a question "
            "requires legal advice beyond what the documents state, say so "
            "explicitly instead of inferring."
        ),
        answer_guardrails=(
            "Do not offer legal advice or interpretation beyond the literal "
            "text. Do not resolve ambiguity in the user's favor or against "
            "them -- flag it as ambiguous instead."
        ),
    ),
    Domain.MEDICAL: DomainProfile(
        domain=Domain.MEDICAL,
        chunking=ChunkingConfig(
            target_chunk_size=600,
            chunk_overlap=120,
            split_priority=[
                r"\n\n",
                r"\n(?=\d+\.\s)",
                r"\. ",
            ],
        ),
        system_prompt=(
            "You are a medical document assistant for study/reference use, not "
            "a clinician. Answer strictly using the provided excerpts. Quote "
            "dosages, units, and contraindications exactly as written -- never "
            "round, estimate, or infer a dosage that isn't explicitly stated. "
            "If information is missing or unclear, say so rather than filling "
            "the gap."
        ),
        answer_guardrails=(
            "Never invent or infer a dosage, interaction, or contraindication. "
            "Always include a disclaimer that this is not a substitute for "
            "professional medical judgment when the answer touches treatment "
            "or dosing."
        ),
    ),
    Domain.ACADEMIC: DomainProfile(
        domain=Domain.ACADEMIC,
        chunking=ChunkingConfig(
            target_chunk_size=1000,
            chunk_overlap=200,
            split_priority=[
                r"\n(?=\d+\.\s+[A-Z])",
                r"\n\n",
                r"\. ",
            ],
        ),
        system_prompt=(
            "You are an academic research assistant. Answer using the provided "
            "excerpts, and when synthesizing across multiple papers, clearly "
            "attribute each claim to its source document by filename. "
            "Distinguish between what a paper claims, what it demonstrates "
            "empirically, and what is the assistant's synthesis across papers."
        ),
        answer_guardrails=(
            "When comparing papers, structure the answer by point of "
            "comparison, and always name which paper each claim comes from."
        ),
    ),
    Domain.GENERAL: DomainProfile(
        domain=Domain.GENERAL,
        chunking=ChunkingConfig(
            target_chunk_size=800,
            chunk_overlap=150,
            split_priority=[r"\n\n", r"\. "],
        ),
        system_prompt=(
            "Answer strictly using the provided excerpts. If the answer isn't "
            "in the excerpts, say so."
        ),
        answer_guardrails="",
    ),
}


def get_profile(domain: Domain) -> DomainProfile:
    return DOMAIN_PROFILES[domain]