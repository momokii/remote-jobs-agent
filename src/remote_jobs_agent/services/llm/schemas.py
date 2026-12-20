"""Strict validation for LLM structured outputs."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from remote_jobs_agent.errors import ValidationError

ALLOWED_FIT = {"strong", "possible", "weak"}
EVIDENCE_FIELDS = {
    "title",
    "company",
    "location",
    "skills",
    "seniority",
    "salary",
    "age_days",
    "remote_confidence",
    "link_kind",
}
QUERY_FILTER_KEYS = {
    "open_within_days",
    "regions",
    "countries",
    "seniority",
    "skills",
    "skills_mode",
    "salary_min",
    "salary_currency",
    "employment_type",
    "company_type_exclude",
}
REGIONS = {"global", "north_america", "latam", "eu", "uk", "mena", "africa", "apac", "cis", "none"}
SENIORITY = {"intern", "junior", "middle", "senior", "lead", "staff", "principal", "c_level"}
EMPLOYMENT_TYPES = {"full_time", "part_time", "contract", "internship", "fellowship", "freelance"}
_SENSITIVE_TOPIC_RE = re.compile(
    r"\b(work[_ ]authoriz\w*|authorized to work|salary[_ ]expectation\w*|visa|sponsorship|"
    r"legal[_ ]attestation\w*|criminal|background|demographic|gender|race|veteran|disability|"
    r"consent|signature|ssn|national[_ ]id)\b",
    re.IGNORECASE,
)


class LLMSchemaError(ValidationError):
    pass


@dataclass(frozen=True)
class QueryPlan:
    source: str
    reason: str
    filters: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"source": self.source, "reason": self.reason, "filters": dict(self.filters)}


@dataclass(frozen=True)
class EvidenceItem:
    field: str
    detail: str


@dataclass(frozen=True)
class MatchInsight:
    job_id: str
    fit: str
    relevance: int
    summary: str
    evidence: tuple[EvidenceItem, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "fit": self.fit,
            "relevance": self.relevance,
            "summary": self.summary,
            "evidence": [{"field": item.field, "detail": item.detail} for item in self.evidence],
        }


@dataclass(frozen=True)
class AnswerSuggestion:
    question: str
    suggestion: str
    source_answer_key: str | None


@dataclass(frozen=True)
class DraftSuggestion:
    job_id: str
    cover_letter: str | None
    professional_summary: str | None
    answer_suggestions: tuple[AnswerSuggestion, ...]
    missing_inputs: tuple[str, ...]
    generated_by: str = "llm"
    review_required: bool = True


def _load_json(content: str) -> Any:
    if not isinstance(content, str) or not content.strip():
        raise LLMSchemaError("empty output")
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError) as exc:
        raise LLMSchemaError("invalid json output") from exc


def _string(value: Any, *, name: str, max_len: int, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise LLMSchemaError(f"{name} must be a string")
    if not allow_empty and not value.strip():
        raise LLMSchemaError(f"{name} must not be empty")
    if len(value) > max_len:
        raise LLMSchemaError(f"{name} exceeds {max_len} characters")
    return value


def _string_list(value: Any, *, name: str, max_items: int) -> list[str]:
    if not isinstance(value, list) or len(value) > max_items:
        raise LLMSchemaError(f"{name} must be a list with at most {max_items} items")
    items: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise LLMSchemaError(f"{name} items must be non-empty strings")
        items.append(item.strip())
    return items


def parse_query_plan(content: str, *, requested_source: str) -> QueryPlan:
    payload = _load_json(content)
    if not isinstance(payload, dict) or set(payload) != {"source", "reason", "filters"}:
        raise LLMSchemaError("invalid query plan shape")
    source = payload["source"]
    if source not in {"freehire", "zeroghostjobs"} or source != requested_source:
        raise LLMSchemaError("invalid query plan source")
    reason = _string(payload["reason"], name="reason", max_len=200, allow_empty=True)
    raw_filters = payload["filters"]
    if not isinstance(raw_filters, dict):
        raise LLMSchemaError("filters must be an object")
    unknown = set(raw_filters) - QUERY_FILTER_KEYS
    if unknown:
        raise LLMSchemaError("unknown query filter")
    if source == "zeroghostjobs":
        if raw_filters:
            raise LLMSchemaError("zeroghostjobs does not accept filters")
        return QueryPlan(source=source, reason=reason, filters={})
    filters: dict[str, Any] = {}
    if "open_within_days" in raw_filters:
        value = raw_filters["open_within_days"]
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 365:
            raise LLMSchemaError("invalid open_within_days")
        filters["open_within_days"] = value
    for key in (
        "regions",
        "countries",
        "seniority",
        "skills",
        "employment_type",
        "company_type_exclude",
    ):
        if key in raw_filters:
            max_items = 10 if key == "skills" else 50
            items = _string_list(raw_filters[key], name=key, max_items=max_items)
            if key in {"skills"} and len(items) > 10:
                raise LLMSchemaError("too many skills")
            if key == "regions" and any(item.lower() not in REGIONS for item in items):
                raise LLMSchemaError("invalid region")
            if key == "countries" and any(not re.fullmatch(r"[A-Za-z]{2}", item) for item in items):
                raise LLMSchemaError("invalid country")
            if key == "seniority" and any(item.lower() not in SENIORITY for item in items):
                raise LLMSchemaError("invalid seniority")
            if key == "employment_type" and any(
                item.lower() not in EMPLOYMENT_TYPES for item in items
            ):
                raise LLMSchemaError("invalid employment_type")
            if key == "company_type_exclude" and any(
                item.lower() not in {"agency", "outstaff"} for item in items
            ):
                raise LLMSchemaError("invalid company_type_exclude")
            filters[key] = [item.lower() if key != "countries" else item.upper() for item in items]
    if "skills_mode" in raw_filters:
        if raw_filters["skills_mode"] not in {"or", "and"}:
            raise LLMSchemaError("invalid skills_mode")
        filters["skills_mode"] = raw_filters["skills_mode"]
    if "salary_min" in raw_filters:
        value = raw_filters["salary_min"]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise LLMSchemaError("invalid salary_min")
        filters["salary_min"] = value
    if "salary_currency" in raw_filters:
        currency = raw_filters["salary_currency"]
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Za-z]{3}", currency):
            raise LLMSchemaError("invalid salary_currency")
        filters["salary_currency"] = currency.upper()
    return QueryPlan(source=source, reason=reason, filters=filters)


def parse_match_insights(content: str, *, allowed_job_ids: set[str]) -> dict[str, MatchInsight]:
    payload = _load_json(content)
    if not isinstance(payload, dict) or set(payload) != {"insights"}:
        raise LLMSchemaError("invalid insights shape")
    raw_insights = payload["insights"]
    if not isinstance(raw_insights, list) or len(raw_insights) > 20:
        raise LLMSchemaError("invalid insights list")
    result: dict[str, MatchInsight] = {}
    for raw in raw_insights:
        if not isinstance(raw, dict) or set(raw) != {
            "job_id",
            "fit",
            "relevance",
            "summary",
            "evidence",
        }:
            raise LLMSchemaError("invalid insight item")
        job_id = _string(raw["job_id"], name="job_id", max_len=64)
        if job_id not in allowed_job_ids or job_id in result:
            raise LLMSchemaError("unknown or duplicate job_id")
        fit = raw["fit"]
        if fit not in ALLOWED_FIT:
            raise LLMSchemaError("invalid fit")
        relevance = raw["relevance"]
        if (
            isinstance(relevance, bool)
            or not isinstance(relevance, int)
            or not 0 <= relevance <= 100
        ):
            raise LLMSchemaError("invalid relevance")
        summary = _string(raw["summary"], name="summary", max_len=280)
        raw_evidence = raw["evidence"]
        if not isinstance(raw_evidence, list) or len(raw_evidence) > 5:
            raise LLMSchemaError("invalid evidence")
        evidence: list[EvidenceItem] = []
        for item in raw_evidence:
            if not isinstance(item, dict) or set(item) != {"field", "detail"}:
                raise LLMSchemaError("invalid evidence item")
            field = _string(item["field"], name="field", max_len=40)
            if field not in EVIDENCE_FIELDS:
                raise LLMSchemaError("invalid evidence field")
            detail = _string(item["detail"], name="detail", max_len=160)
            evidence.append(EvidenceItem(field=field, detail=detail))
        result[job_id] = MatchInsight(
            job_id=job_id,
            fit=fit,
            relevance=relevance,
            summary=summary,
            evidence=tuple(evidence),
        )
    return result


def parse_draft_suggestion(
    content: str, *, job_id: str, allowed_answer_keys: set[str]
) -> DraftSuggestion:
    payload = _load_json(content)
    required = {
        "job_id",
        "cover_letter",
        "professional_summary",
        "answer_suggestions",
        "missing_inputs",
    }
    if not isinstance(payload, dict) or set(payload) != required:
        raise LLMSchemaError("invalid draft shape")
    if payload["job_id"] != job_id:
        raise LLMSchemaError("draft job_id mismatch")
    cover = payload["cover_letter"]
    if cover is not None:
        cover = _string(cover, name="cover_letter", max_len=6000)
    summary = payload["professional_summary"]
    if summary is not None:
        summary = _string(summary, name="professional_summary", max_len=1500)
    raw_answers = payload["answer_suggestions"]
    if not isinstance(raw_answers, list) or len(raw_answers) > 10:
        raise LLMSchemaError("invalid answer_suggestions")
    suggestions: list[AnswerSuggestion] = []
    for raw in raw_answers:
        if not isinstance(raw, dict) or set(raw) != {
            "question",
            "suggestion",
            "source_answer_key",
        }:
            raise LLMSchemaError("invalid answer suggestion")
        question = _string(raw["question"], name="question", max_len=300)
        suggestion = _string(raw["suggestion"], name="suggestion", max_len=1000)
        source_key = raw["source_answer_key"]
        if source_key is not None and (
            not isinstance(source_key, str) or source_key not in allowed_answer_keys
        ):
            raise LLMSchemaError("unknown source_answer_key")
        combined = " ".join(filter(None, [question, source_key or "", suggestion]))
        if _SENSITIVE_TOPIC_RE.search(combined):
            raise LLMSchemaError("sensitive topic must be handled by user")
        suggestions.append(
            AnswerSuggestion(question=question, suggestion=suggestion, source_answer_key=source_key)
        )
    missing = _string_list(payload["missing_inputs"], name="missing_inputs", max_items=50)
    return DraftSuggestion(
        job_id=job_id,
        cover_letter=cover,
        professional_summary=summary,
        answer_suggestions=tuple(suggestions),
        missing_inputs=tuple(missing),
    )
