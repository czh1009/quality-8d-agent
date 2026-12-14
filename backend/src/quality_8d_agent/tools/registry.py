"""Read-only tool registry (CAP-03) and OpenAI function-calling schemas."""

from __future__ import annotations

from typing import Any

from ..db.repository import FactoryRepository


MANDATORY_DIMENSIONS: tuple[str, ...] = ("inspection", "production_ecn", "maintenance", "iqc")

TOOL_DIMENSION_MAP: dict[str, str] = {
    "query_complaints_inspection": "inspection",
    "query_production_and_ecn": "production_ecn",
    "query_maintenance_logs": "maintenance",
    "query_iqc_materials": "iqc",
    "search_historical_8d_and_sisters": "memory",
}

SUBMIT_TOOL_NAME = "submit_d4_investigation"


def _clamp_limit(raw_limit: Any, default: int = 20) -> int:
    if raw_limit is None or isinstance(raw_limit, bool):
        return default
    try:
        val = int(raw_limit)
    except (TypeError, ValueError):
        return default
    return min(max(val, 1), 20)


def _opt_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _annotate_records(
    records: list[dict[str, Any]],
    source_id: str,
    pk_field: str,
) -> list[dict[str, Any]]:
    annotated: list[dict[str, Any]] = []
    for rec in records:
        item = dict(rec)
        item["source_id"] = source_id
        item["primary_key"] = str(item.get(pk_field, ""))
        annotated.append(item)
    return annotated


_CITATION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "source_id": {
            "type": "string",
            "enum": ["DS-01", "DS-02", "DS-03", "DS-04", "DS-05", "OFFLINE"],
        },
        "record_id": {"type": "string"},
        "excerpt": {"type": "string"},
        "relevance_note": {"type": "string"},
    },
    "required": ["source_id", "record_id", "excerpt"],
}

_ROOT_CAUSE_ITEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": ["occurrence", "escape"]},
        "summary": {"type": "string"},
        "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        "citations": {"type": "array", "items": _CITATION_SCHEMA},
    },
    "required": ["category", "summary", "confidence", "citations"],
}

_FOLLOW_UP_ITEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "department": {"type": "string"},
        "target_record_or_test": {"type": "string"},
        "reason": {"type": "string"},
    },
    "required": ["department", "target_record_or_test", "reason"],
}


class ToolRegistry:
    """Strictly read-only factory data query registry (CAP-03) with OpenAI schemas."""

    def __init__(self, repo: FactoryRepository) -> None:
        self.repo = repo

    def dimension_for_tool(self, tool_name: str) -> str | None:
        """Return investigation dimension mapped to a read-only query tool, or None."""
        return TOOL_DIMENSION_MAP.get(tool_name)

    def openai_schemas(self, include_submit_tool: bool = True) -> list[dict[str, Any]]:
        """Return OpenAI tool-calling schemas for read-only tools and optional submit tool."""
        schemas: list[dict[str, Any]] = [
            {
                "type": "function",
                "function": {
                    "name": "query_complaints_inspection",
                    "description": (
                        "Query DS-01 complaints_inspection (COMPLAINT, IPQC, OQC records). "
                        "Omit record_type when passing batch_id to fetch COMPLAINT, IPQC, and OQC together in one call. "
                        "Note any testing jig IDs (e.g. JIG-LEAK-02) in inspection remarks."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "complaint_id": {"type": "string", "description": "Exact record_id e.g. CMP-2026-001"},
                            "batch_id": {"type": "string", "description": "Production batch_id e.g. WO-260410-A"},
                            "part_no": {"type": "string", "description": "Part number e.g. SENS-HSG-301"},
                            "record_type": {"type": "string", "enum": ["COMPLAINT", "IPQC", "OQC"]},
                            "before_time": {"type": "string", "description": "Upper timestamp bound (YYYY-MM-DD HH:MM:SS)"},
                            "after_time": {"type": "string", "description": "Lower timestamp bound (YYYY-MM-DD HH:MM:SS)"},
                            "keyword": {"type": "string", "description": "Keyword for Chinese/BM25 ranking"},
                            "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 20},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "query_production_and_ecn",
                    "description": (
                        "Query DS-02 production_ecn (WORK_ORDER and ECN records). "
                        "When querying ECNs (doc_type='ECN'), pass part_no only (do NOT pass batch_id or material_lot_id, as ECNs often use N/A or *-ALL)."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "batch_id": {"type": "string", "description": "Work order batch_id or doc_id"},
                            "part_no": {"type": "string", "description": "Part number (also matches ECN cross-part notes)"},
                            "machine_id": {"type": "string", "description": "Injection machine ID e.g. INJ-02"},
                            "doc_type": {"type": "string", "enum": ["WORK_ORDER", "ECN"]},
                            "mold_id": {"type": "string", "description": "Mold ID e.g. MOLD-301"},
                            "material_lot_id": {"type": "string", "description": "Material lot ID e.g. PA66-260328-B2"},
                            "before_time": {"type": "string", "description": "Filter prod_start_time <= before_time"},
                            "after_time": {"type": "string", "description": "Filter prod_end_time >= after_time"},
                            "keyword": {"type": "string", "description": "Keyword for Chinese/BM25 ranking"},
                            "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 20},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "query_maintenance_logs",
                    "description": (
                        "Query DS-03 maintenance_logs (MACHINE, MOLD, JIG repairs/checks/calibrations). "
                        "Always check event_timestamp against batch prod_end_time to avoid post-completion false leads."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "asset_id": {"type": "string", "description": "Asset ID e.g. MOLD-301, INJ-05, JIG-LEAK-02"},
                            "asset_type": {"type": "string", "enum": ["MACHINE", "MOLD", "JIG"]},
                            "mold_cavity": {"type": "string", "description": "Mold cavity e.g. 3#, ALL, N/A"},
                            "before_time": {"type": "string", "description": "Filter event_timestamp <= before_time"},
                            "after_time": {"type": "string", "description": "Filter event_timestamp >= after_time"},
                            "keyword": {"type": "string", "description": "Keyword for Chinese/BM25 ranking"},
                            "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 20},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "query_iqc_materials",
                    "description": (
                        "Query DS-04 iqc_materials (incoming material & insert inspection logs). "
                        "Check measured_value vs spec_limit for borderline PASS lots."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "material_lot_id": {"type": "string", "description": "Material lot ID e.g. PA66-260328-B2"},
                            "supplier_name": {"type": "string", "description": "Supplier name filter"},
                            "material_spec": {"type": "string", "description": "Material spec filter"},
                            "keyword": {"type": "string", "description": "Keyword for Chinese/BM25 ranking"},
                            "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 20},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_historical_8d_and_sisters",
                    "description": (
                        "Query DS-05 verified historical_8d_archive and sister parts sharing processes/materials. "
                        "Use for hypothesis hints and read-across part discovery; never cite DS-05 alone without DS-01~04 evidence."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "part_no": {"type": "string", "description": "Part number to find sister parts and past 8Ds"},
                            "symptom_query": {"type": "string", "description": "Defect symptom description"},
                            "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 10},
                        },
                    },
                },
            },
        ]

        if include_submit_tool:
            schemas.append(
                {
                    "type": "function",
                    "function": {
                        "name": SUBMIT_TOOL_NAME,
                        "description": (
                            "Submit the structured D4 root-cause investigation result (PROPOSE_ROOT_CAUSE or INSUFFICIENT_EVIDENCE) "
                            "after gathering evidence across all mandatory dimensions. "
                            "When decision='PROPOSE_ROOT_CAUSE', both occurrence_causes and escape_causes must be non-empty and each item must cite real record_id(s) returned by tools."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "decision": {
                                    "type": "string",
                                    "enum": ["PROPOSE_ROOT_CAUSE", "INSUFFICIENT_EVIDENCE"],
                                },
                                "occurrence_causes": {
                                    "type": "array",
                                    "items": _ROOT_CAUSE_ITEM_SCHEMA,
                                },
                                "escape_causes": {
                                    "type": "array",
                                    "items": _ROOT_CAUSE_ITEM_SCHEMA,
                                },
                                "excluded_hypotheses": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                                "read_across_parts": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                                "follow_up_checklist": {
                                    "type": "array",
                                    "items": _FOLLOW_UP_ITEM_SCHEMA,
                                },
                                "reasoning_summary": {"type": "string"},
                            },
                            "required": ["decision", "reasoning_summary"],
                        },
                    },
                }
            )
        return schemas

    def execute(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Execute a strictly read-only query tool and return annotated records."""
        if tool_name not in TOOL_DIMENSION_MAP:
            return {"error": f"Read-only violation or unknown tool: {tool_name}"}

        args = arguments if isinstance(arguments, dict) else {}
        dimension = TOOL_DIMENSION_MAP[tool_name]

        if tool_name == "query_complaints_inspection":
            limit = _clamp_limit(args.get("limit"), default=20)
            rows = self.repo.query_complaints_inspection(
                complaint_id=_opt_str(args.get("complaint_id")),
                batch_id=_opt_str(args.get("batch_id")),
                part_no=_opt_str(args.get("part_no")),
                record_type=_opt_str(args.get("record_type")),
                before_time=_opt_str(args.get("before_time")),
                after_time=_opt_str(args.get("after_time")),
                keyword=_opt_str(args.get("keyword")),
                limit=limit,
            )
            annotated = _annotate_records(rows, "DS-01", "record_id")
            return {
                "source_id": "DS-01",
                "dimension": dimension,
                "count": len(annotated),
                "records": annotated,
            }

        if tool_name == "query_production_and_ecn":
            limit = _clamp_limit(args.get("limit"), default=20)
            rows = self.repo.query_production_and_ecn(
                batch_id=_opt_str(args.get("batch_id")),
                part_no=_opt_str(args.get("part_no")),
                machine_id=_opt_str(args.get("machine_id")),
                doc_type=_opt_str(args.get("doc_type")),
                mold_id=_opt_str(args.get("mold_id")),
                material_lot_id=_opt_str(args.get("material_lot_id")),
                before_time=_opt_str(args.get("before_time")),
                after_time=_opt_str(args.get("after_time")),
                keyword=_opt_str(args.get("keyword")),
                limit=limit,
            )
            annotated = _annotate_records(rows, "DS-02", "doc_id")
            return {
                "source_id": "DS-02",
                "dimension": dimension,
                "count": len(annotated),
                "records": annotated,
            }

        if tool_name == "query_maintenance_logs":
            limit = _clamp_limit(args.get("limit"), default=20)
            rows = self.repo.query_maintenance_logs(
                asset_id=_opt_str(args.get("asset_id")),
                asset_type=_opt_str(args.get("asset_type")),
                mold_cavity=_opt_str(args.get("mold_cavity")),
                before_time=_opt_str(args.get("before_time")),
                after_time=_opt_str(args.get("after_time")),
                keyword=_opt_str(args.get("keyword")),
                limit=limit,
            )
            annotated = _annotate_records(rows, "DS-03", "log_id")
            return {
                "source_id": "DS-03",
                "dimension": dimension,
                "count": len(annotated),
                "records": annotated,
            }

        if tool_name == "query_iqc_materials":
            limit = _clamp_limit(args.get("limit"), default=20)
            rows = self.repo.query_iqc_materials(
                material_lot_id=_opt_str(args.get("material_lot_id")),
                supplier_name=_opt_str(args.get("supplier_name")),
                material_spec=_opt_str(args.get("material_spec")),
                keyword=_opt_str(args.get("keyword")),
                limit=limit,
            )
            annotated = _annotate_records(rows, "DS-04", "iqc_id")
            return {
                "source_id": "DS-04",
                "dimension": dimension,
                "count": len(annotated),
                "records": annotated,
            }

        # search_historical_8d_and_sisters
        limit = _clamp_limit(args.get("limit"), default=10)
        result = self.repo.search_historical_8d_and_sisters(
            part_no=_opt_str(args.get("part_no")),
            symptom_query=_opt_str(args.get("symptom_query")),
            limit=limit,
        )
        annotated_cases = _annotate_records(result.get("verified_cases", []), "DS-05", "case_id")
        return {
            "source_id": "DS-05",
            "dimension": dimension,
            "count": len(annotated_cases),
            "verified_cases": annotated_cases,
            "sister_parts": list(result.get("sister_parts", [])),
        }
