import re
from dataclasses import dataclass
from enum import Enum

from app.features.documents.ingestion.profiling import (
    SPREADSHEET_FORMATS,
    DocumentProfile,
)


class DocumentType(str, Enum):
    GENERAL_TEXT = "general_text"
    EMPLOYEE_POLICY = "employee_policy"
    LEGAL_DOCUMENT = "legal_document"
    RESEARCH_PAPER = "research_paper"
    INVOICE_FINANCIAL = "invoice_financial"
    REPORT_MANUAL = "report_manual"
    SPREADSHEET = "spreadsheet"
    SCANNED_DOCUMENT = "scanned_document"
    UNKNOWN_MIXED = "unknown_mixed"


@dataclass(frozen=True)
class ClassificationResult:
    document_type: DocumentType
    confidence: float
    reasons: tuple[str, ...] = ()


_CATEGORY_TERMS = {
    DocumentType.EMPLOYEE_POLICY: (
        "employee",
        "employees",
        "leave entitlement",
        "annual leave",
        "casual leave",
        "employee handbook",
        "workplace policy",
        "benefits",
    ),
    DocumentType.LEGAL_DOCUMENT: (
        "agreement",
        "contract",
        "whereas",
        "governing law",
        "termination",
        "indemnity",
        "indemnification",
        "hereinafter",
        "clause",
    ),
    DocumentType.RESEARCH_PAPER: (
        "abstract",
        "introduction",
        "methodology",
        "methods",
        "results",
        "discussion",
        "references",
        "doi",
        "literature review",
        "hypothesis",
    ),
    DocumentType.INVOICE_FINANCIAL: (
        "invoice",
        "invoice number",
        "bill to",
        "subtotal",
        "tax",
        "amount due",
        "purchase order",
        "balance due",
        "financial statement",
    ),
    DocumentType.REPORT_MANUAL: (
        "annual report",
        "executive summary",
        "user guide",
        "manual",
        "procedure",
        "operating instructions",
        "recommendations",
    ),
}
_AMBIGUITY_MARGIN = 1
_MIN_CATEGORY_SIGNALS = 2


def _document_text(items: list[dict]) -> str:
    content = [
        item.get("content", "")
        for item in items
        if isinstance(item.get("content"), str)
    ]
    return re.sub(r"\s+", " ", " ".join(content)).casefold()


def classify_document(
    profile: DocumentProfile,
    items: list[dict],
) -> ClassificationResult:
    if profile.has_scanned_pages and not profile.text_sufficient:
        return ClassificationResult(
            document_type=DocumentType.SCANNED_DOCUMENT,
            confidence=0.9,
            reasons=("image_pages_with_insufficient_extracted_text",),
        )

    if not profile.text_sufficient:
        return ClassificationResult(
            document_type=DocumentType.UNKNOWN_MIXED,
            confidence=0.0,
            reasons=("insufficient_extracted_text",),
        )

    if (
        profile.document_format in SPREADSHEET_FORMATS
        and (profile.has_tables or profile.has_repetitive_records)
    ):
        return ClassificationResult(
            document_type=DocumentType.SPREADSHEET,
            confidence=0.95,
            reasons=("spreadsheet_format_with_tabular_content",),
        )

    text = _document_text(items)
    scores = {
        document_type: sum(
            re.search(rf"\b{re.escape(term)}\b", text) is not None
            for term in terms
        )
        for document_type, terms in _CATEGORY_TERMS.items()
    }
    ranked = sorted(scores.items(), key=lambda result: result[1], reverse=True)
    best_type, best_score = ranked[0]
    second_score = ranked[1][1]

    if best_score >= _MIN_CATEGORY_SIGNALS:
        if best_score - second_score < _AMBIGUITY_MARGIN:
            return ClassificationResult(
                document_type=DocumentType.UNKNOWN_MIXED,
                confidence=0.4,
                reasons=("ambiguous_category_signals",),
            )

        confidence = min(0.98, 0.62 + (best_score * 0.06))
        return ClassificationResult(
            document_type=best_type,
            confidence=round(confidence, 2),
            reasons=(f"matched_{best_score}_category_signals",),
        )

    if best_score:
        if second_score == 0:
            return ClassificationResult(
                document_type=DocumentType.GENERAL_TEXT,
                confidence=0.55,
                reasons=("insufficient_specialized_category_signals",),
            )
        return ClassificationResult(
            document_type=DocumentType.UNKNOWN_MIXED,
            confidence=0.45,
            reasons=("weak_category_signals",),
        )

    return ClassificationResult(
        document_type=DocumentType.GENERAL_TEXT,
        confidence=0.7,
        reasons=("no_specialized_category_signals",),
    )
