"""
Contract between rag/ (Priya) and nli/ (Khushi).
DRAFT — agree on this together before building, and change it only together.
"""

from dataclasses import dataclass
from typing import List, Literal


@dataclass
class PastStatement:
    """One earlier statement returned by rag.retrieve()."""
    source_id: str
    text: str
    posted_at: str        # ISO 8601, UTC
    score: float          # cosine similarity, higher = more similar


# rag:  retrieve(profile_id: str, text: str, posted_at: str, k: int = 5) -> List[PastStatement]
#       Only the same profile_id, only posted_at earlier than the new statement.


@dataclass
class NLIResult:
    """Output of nli.classify(premise=earlier text, hypothesis=new text)."""
    label: Literal["contradiction", "neutral", "entailment"]
    confidence: float     # 0.0 to 1.0


@dataclass
class Flag:
    """One contradiction shown on the dashboard, produced by /check."""
    new_source_id: str
    past_source_id: str
    label: str
    confidence: float


FlagList = List[Flag]
