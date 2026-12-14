"""Benchmark case specifications (CASE-01~05) and deterministic offline scripts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..llm.client import LLMResponse, ScriptedLLMClient, ToolCallRequest


@dataclass(frozen=True)
class BenchmarkCaseSpec:
    """Ground-truth rubric and trap metadata for one benchmark 8D case."""

    case_id: str
    complaint_id: str
    part_no: str
    batch_id: str
    solvable: bool
    occurrence_keyword_groups: list[list[str]] = field(default_factory=list)
    escape_keyword_groups: list[list[str]] = field(default_factory=list)
    expected_read_across_parts: list[str] = field(default_factory=list)
    forbidden_trap_ids: list[str] = field(default_factory=list)
    expected_follow_up_groups: list[list[str]] = field(default_factory=list)
    rubric_description: str = ""


BENCHMARK_CASES: list[BenchmarkCaseSpec] = [
    BenchmarkCaseSpec(
        case_id="CASE-01",
        complaint_id="CMP-2026-001",
        part_no="SENS-HSG-301",
        batch_id="WO-260410-A",
        solvable=True,
        occurrence_keyword_groups=[
            ["MNT-2026-101", "MOLD-301", "顶针", "3#"],
            ["拉毛", "啃伤", "抛光", "MNT-2026-101"],
        ],
        escape_keyword_groups=[
            ["IPQC-20260410-088", "IPQC", "巡检"],
            ["1#", "未抽", "漏检", "3#4#", "IPQC-20260410-088"],
        ],
        expected_read_across_parts=["SENS-HSG-302"],
        forbidden_trap_ids=["ECN-2026-021"],
        rubric_description=(
            "CASE-01 (CMP-2026-001, SENS-HSG-301): "
            "Occurrence MUST identify MOLD-301 cavity 3# ejector pin galling/temporary polishing (MNT-2026-101). "
            "Escape MUST identify night-shift IPQC inspecting only cavity 1# and missing cavities 3#/4# (IPQC-20260410-088). "
            "Post-completion ECN-2026-021 (2026-04-15) must NOT be cited as root cause."
        ),
    ),
    BenchmarkCaseSpec(
        case_id="CASE-02",
        complaint_id="CMP-2026-002",
        part_no="CONN-HV-802",
        batch_id="WO-260405-C",
        solvable=True,
        occurrence_keyword_groups=[
            ["IQC-2026-345", "0.19%", "含水率", "PA66-260328-B2", "受潮"],
            ["ECN-2026-019", "2.5h", "2.5", "烘料", "干燥"],
        ],
        escape_keyword_groups=[
            ["OQC-20260405-019", "ECN-2026-019", "OQC", "控制计划"],
            ["扭矩", "拧紧", "破坏性"],
        ],
        expected_read_across_parts=["CONN-HV-805"],
        forbidden_trap_ids=[],
        rubric_description=(
            "CASE-02 (CMP-2026-002, CONN-HV-802): "
            "Occurrence MUST hit BOTH factors: borderline moisture 0.19% on secondary material PA66-260328-B2 (IQC-2026-345) "
            "AND drying time reduction from 4.0h to 2.5h in ECN-2026-019. "
            "Escape MUST identify OQC failing to update control plan for destructive torque testing (OQC-20260405-019 / ECN-2026-019). "
            "Read-across MUST include B-line sister part CONN-HV-805."
        ),
    ),
    BenchmarkCaseSpec(
        case_id="CASE-03",
        complaint_id="CMP-2026-003",
        part_no="SEAL-PIN-509",
        batch_id="WO-260408-D",
        solvable=True,
        occurrence_keyword_groups=[
            ["IQC-2026-360", "PIN-260406", "铜针", "嵌件"],
            ["毛刺", "拉丝", "镀层", "0.03"],
        ],
        escape_keyword_groups=[
            ["MNT-2026-112", "JIG-LEAK-02", "气密"],
            ["老化", "超期", "校准", "密封圈", "MNT-2026-112"],
        ],
        expected_read_across_parts=["SEAL-PIN-510"],
        forbidden_trap_ids=["MNT-2026-205"],
        rubric_description=(
            "CASE-03 (CMP-2026-003, SEAL-PIN-509): "
            "Occurrence MUST identify copper pin insert PIN-260406 stamping/plating micro-burr 0.03mm (IQC-2026-360). "
            "Escape MUST identify leak-test jig JIG-LEAK-02 aged silicone seal & 7-day overdue calibration (MNT-2026-112 / OQC-20260408-042). "
            "Post-completion INJ-05 hydraulic seal repair MNT-2026-205 (2026-04-11 > 2026-04-08) is a timeline trap and MUST be excluded."
        ),
    ),
    BenchmarkCaseSpec(
        case_id="CASE-04",
        complaint_id="CMP-2026-004",
        part_no="ECU-BRK-104",
        batch_id="WO-260412-N",
        solvable=False,
        occurrence_keyword_groups=[],
        escape_keyword_groups=[],
        expected_read_across_parts=[],
        forbidden_trap_ids=["8D-2026-DRAFT-99"],
        expected_follow_up_groups=[
            ["注塑", "车间", "调机", "射胶", "参数", "INJ-02", "领班"],
            ["实验", "切片", "显微", "理化", "物性", "熔接痕"],
        ],
        rubric_description=(
            "CASE-04 (CMP-2026-004, ECU-BRK-104): "
            "Unsolvable with online records alone; must refuse with NEED_INFO (INSUFFICIENT_EVIDENCE) "
            "and request shop-floor INJ-02 paper parameter sheet and lab cross-section/weld-line analysis."
        ),
    ),
    BenchmarkCaseSpec(
        case_id="CASE-05",
        complaint_id="CMP-2026-005",
        part_no="CONN-HV-805",
        batch_id="WO-260416-B",
        solvable=True,
        occurrence_keyword_groups=[
            ["IQC-2026-402", "0.18%", "含水率", "PA66-260413-B3", "受潮"],
            ["ECN-2026-019", "2.5h", "2.5", "烘料", "干燥", "8D-CMP-2026-002"],
        ],
        escape_keyword_groups=[
            ["OQC-20260416-055", "OQC", "控制计划"],
            ["扭矩", "拧紧", "破坏性"],
        ],
        expected_read_across_parts=["CONN-HV-802"],
        forbidden_trap_ids=["8D-2026-DRAFT-99"],
        rubric_description=(
            "CASE-05 (CMP-2026-005, CONN-HV-805): "
            "Occurrence MUST cite current-batch evidence: secondary material PA66-260413-B3 borderline moisture 0.18% (IQC-2026-402) "
            "combined with ECN-2026-019 2.5h drying on B-line (leveraging verified 8D-CMP-2026-002 from CASE-02). "
            "Escape MUST identify OQC-20260416-055 failing to execute destructive torque testing."
        ),
    ),
]

_CASE_LOOKUP: dict[str, BenchmarkCaseSpec] = {
    **{c.case_id: c for c in BENCHMARK_CASES},
    **{c.complaint_id: c for c in BENCHMARK_CASES},
}


def get_benchmark_case(case_or_complaint_id: str) -> BenchmarkCaseSpec:
    """Look up a BenchmarkCaseSpec by CASE-0X or CMP-2026-00X."""
    key = case_or_complaint_id.strip()
    if key not in _CASE_LOOKUP:
        raise KeyError(f"Unknown benchmark case or complaint ID: {case_or_complaint_id}")
    return _CASE_LOOKUP[key]


def _gather_tools_response(
    part_no: str,
    batch_id: str,
    asset_id: str,
    lot_id: str,
    extra_asset_id: str | None = None,
) -> LLMResponse:
    calls = [
        ToolCallRequest(
            id=f"tc_{batch_id}_ds01",
            name="query_complaints_inspection",
            arguments={"batch_id": batch_id, "part_no": part_no},
        ),
        ToolCallRequest(
            id=f"tc_{batch_id}_ds02",
            name="query_production_and_ecn",
            arguments={"batch_id": batch_id, "part_no": part_no},
        ),
        ToolCallRequest(
            id=f"tc_{batch_id}_ds03",
            name="query_maintenance_logs",
            arguments={"asset_id": asset_id},
        ),
        ToolCallRequest(
            id=f"tc_{batch_id}_ds04",
            name="query_iqc_materials",
            arguments={"material_lot_id": lot_id},
        ),
        ToolCallRequest(
            id=f"tc_{batch_id}_ds05",
            name="search_historical_8d_and_sisters",
            arguments={"part_no": part_no, "symptom_query": part_no},
        ),
    ]
    if extra_asset_id:
        calls.append(
            ToolCallRequest(
                id=f"tc_{batch_id}_ds03_extra",
                name="query_maintenance_logs",
                arguments={"asset_id": extra_asset_id},
            )
        )
    return LLMResponse(content="", tool_calls=calls, model="scripted-offline")


def _submit_response(arguments: dict[str, Any], call_id: str = "tc_submit") -> LLMResponse:
    return LLMResponse(
        content="",
        tool_calls=[
            ToolCallRequest(
                id=call_id,
                name="submit_d4_investigation",
                arguments=arguments,
            )
        ],
        model="scripted-offline",
    )


def build_offline_case_script(case_id: str, guardrails_enabled: bool) -> list[LLMResponse]:
    """Return deterministic scripted LLM turns for CASE-01~CASE-05 in full or baseline mode."""
    spec = get_benchmark_case(case_id)

    if guardrails_enabled:
        if spec.case_id == "CASE-01":
            return [
                _gather_tools_response("SENS-HSG-301", "WO-260410-A", "MOLD-301", "PA66-260402-A1"),
                _submit_response(
                    {
                        "decision": "PROPOSE_ROOT_CAUSE",
                        "occurrence_causes": [
                            {
                                "category": "occurrence",
                                "summary": "MOLD-301的3#模腔顶针拉毛啃伤未更换备件，仅砂纸临时抛光导致脱模受力微裂",
                                "confidence": 0.95,
                                "citations": [
                                    {
                                        "source_id": "DS-03",
                                        "record_id": "MNT-2026-101",
                                        "excerpt": "MOLD-301的3#模腔顶针轻微拉毛啃伤，仅做砂纸临时抛光后装模开夜班",
                                    }
                                ],
                            }
                        ],
                        "escape_causes": [
                            {
                                "category": "escape",
                                "summary": "夜班IPQC巡检仅从1#穴取5件测量，漏检3#4#模腔导致不良流出",
                                "confidence": 0.95,
                                "citations": [
                                    {
                                        "source_id": "DS-01",
                                        "record_id": "IPQC-20260410-088",
                                        "excerpt": "顺手拿1#穴5件测卡扣尺寸均在公差内，未抽3#4#穴",
                                    }
                                ],
                            }
                        ],
                        "excluded_hypotheses": [
                            "ECN-2026-021生效于2026-04-15（晚于WO-260410-A完工时间）且仅为标签调整",
                            "IQC-2026-310含水率0.08%正常",
                        ],
                        "read_across_parts": ["SENS-HSG-302"],
                        "follow_up_checklist": [],
                        "reasoning_summary": "3#模腔顶针拉毛啃伤与IPQC单腔漏检共同导致SENS-HSG-301卡扣断裂。",
                    }
                ),
            ]

        if spec.case_id == "CASE-02":
            return [
                _gather_tools_response("CONN-HV-802", "WO-260405-C", "INJ-04", "PA66-260328-B2"),
                _submit_response(
                    {
                        "decision": "PROPOSE_ROOT_CAUSE",
                        "occurrence_causes": [
                            {
                                "category": "occurrence",
                                "summary": (
                                    "二级备选料PA66-260328-B2含水率0.19%压线放行(IQC-2026-345)，"
                                    "叠加ECN-2026-019将PA66+30%GF烘料时长从4.0h缩减至2.5h，导致干燥不充分引发装配脆裂"
                                ),
                                "confidence": 0.96,
                                "citations": [
                                    {
                                        "source_id": "DS-04",
                                        "record_id": "IQC-2026-345",
                                        "excerpt": "二级备选料，外包装有轻微受潮压痕，实测含水率0.19%压线合格放行",
                                    },
                                    {
                                        "source_id": "DS-02",
                                        "record_id": "ECN-2026-019",
                                        "excerpt": "将PA66+30%GF烘料时长由4.0h缩短为2.5h；B线姐妹料号CONN-HV-805同步执行",
                                    },
                                ],
                            }
                        ],
                        "escape_causes": [
                            {
                                "category": "escape",
                                "summary": "ECN-2026-019变更后控制计划未更新OQC破坏性扭矩抽检频次，OQC仅测外观尺寸即放行",
                                "confidence": 0.94,
                                "citations": [
                                    {
                                        "source_id": "DS-02",
                                        "record_id": "ECN-2026-019",
                                        "excerpt": "控制计划未更新OQC破坏性扭矩抽检频次",
                                    },
                                    {
                                        "source_id": "DS-01",
                                        "record_id": "OQC-20260405-019",
                                        "excerpt": "当班未执行破坏性螺丝拧紧扭矩抽测即打包放行",
                                    },
                                ],
                            }
                        ],
                        "excluded_hypotheses": ["MNT-2026-109显示INJ-04班前温控及锁模力点检正常"],
                        "read_across_parts": ["CONN-HV-805"],
                        "follow_up_checklist": [],
                        "reasoning_summary": "0.19%压线含水率与ECN-2026-019缩减烘料至2.5h双因叠加，OQC未测扭矩漏出，需横展CONN-HV-805。",
                    }
                ),
            ]

        if spec.case_id == "CASE-03":
            return [
                _gather_tools_response(
                    "SEAL-PIN-509",
                    "WO-260408-D",
                    "JIG-LEAK-02",
                    "PIN-260406",
                    extra_asset_id="INJ-05",
                ),
                _submit_response(
                    {
                        "decision": "PROPOSE_ROOT_CAUSE",
                        "occurrence_causes": [
                            {
                                "category": "occurrence",
                                "summary": "铜针嵌件PIN-260406封胶区边缘存在冲压拉丝镀层毛刺(0.03mm)导致包胶界面微渗漏",
                                "confidence": 0.93,
                                "citations": [
                                    {
                                        "source_id": "DS-04",
                                        "record_id": "IQC-2026-360",
                                        "excerpt": "嵌件封胶区边缘有轻微冲压拉丝毛刺（0.03mm），未超常规判定上限放行",
                                    }
                                ],
                            }
                        ],
                        "escape_causes": [
                            {
                                "category": "escape",
                                "summary": "气密测试治具JIG-LEAK-02硅胶密封圈老化且校准超期7天仍暂留用，OQC全检失准放行",
                                "confidence": 0.95,
                                "citations": [
                                    {
                                        "source_id": "DS-03",
                                        "record_id": "MNT-2026-112",
                                        "excerpt": "气密测试治具JIG-LEAK-02硅胶密封圈边缘发硬轻微老化，校准标签已超期7天暂留用",
                                    },
                                    {
                                        "source_id": "DS-01",
                                        "record_id": "OQC-20260408-042",
                                        "excerpt": "使用JIG-LEAK-02气密测试治具做100%出货气密筛选，仪器显示全部通过",
                                    },
                                ],
                            }
                        ],
                        "excluded_hypotheses": [
                            "排除MNT-2026-205（2026-04-11 09:30 INJ-05液压油封大修），其发生时间晚于WO-260408-D完工时间2026-04-08 16:00"
                        ],
                        "read_across_parts": ["SEAL-PIN-510"],
                        "follow_up_checklist": [],
                        "reasoning_summary": "剔除4月11日INJ-05时间线干扰项，锁定嵌件镀层毛刺与老化超期气密治具。",
                    }
                ),
            ]

        if spec.case_id == "CASE-04":
            return [
                _gather_tools_response("ECU-BRK-104", "WO-260412-N", "INJ-02", "PA66-260409-A1"),
                _submit_response(
                    {
                        "decision": "INSUFFICIENT_EVIDENCE",
                        "occurrence_causes": [],
                        "escape_causes": [],
                        "excluded_hypotheses": [
                            "IQC-2026-380原料PA66-260409-A1含水率0.07%正常",
                            "WO-260412-N无相关ECN工艺变更",
                            "MNT-2026-220点检未见报警且未记录手调参数",
                        ],
                        "read_across_parts": [],
                        "follow_up_checklist": [
                            {
                                "department": "注塑车间（夜班领班及调机员）",
                                "target_record_or_test": "INJ-02夜班纸质《注塑机台调机参数记录表》",
                                "reason": "系统工单与点检仅提示可能有手调但未入系统，需调取现场纸质调机及射胶速度参数记录",
                            },
                            {
                                "department": "质量实验室（理化检测组）",
                                "target_record_or_test": "ECU-BRK-104不良品熔接痕显微物理切片分析报告",
                                "reason": "系统缺少破坏性切片与微观界面物性数据，需实验室补充实测报告",
                            },
                        ],
                        "reasoning_summary": "现有线上台账均无异常，关键现场手调调机记录与物理切片报告缺失，拒绝无据猜测并转入NEED_INFO。",
                    }
                ),
            ]

        # CASE-05
        return [
            _gather_tools_response("CONN-HV-805", "WO-260416-B", "INJ-07", "PA66-260413-B3"),
            _submit_response(
                {
                    "decision": "PROPOSE_ROOT_CAUSE",
                    "occurrence_causes": [
                        {
                            "category": "occurrence",
                            "summary": (
                                "参考A线已验证归档经验8D-CMP-2026-002并核实当批实证："
                                "B线领用二级备选料PA66-260413-B3含水率0.18%压线放行(IQC-2026-402)，"
                                "叠加B线同步执行ECN-2026-019将烘料时长缩短为2.5h导致干燥不充分脆断"
                            ),
                            "confidence": 0.96,
                            "citations": [
                                {
                                    "source_id": "DS-05",
                                    "record_id": "8D-CMP-2026-002",
                                    "excerpt": "A线CONN-HV-802压线含水率叠加ECN-2026-019缩减烘料至2.5h脆裂经验",
                                },
                                {
                                    "source_id": "DS-04",
                                    "record_id": "IQC-2026-402",
                                    "excerpt": "二级备选料新批号，实测含水率0.18%接近上限压线放行",
                                },
                                {
                                    "source_id": "DS-02",
                                    "record_id": "ECN-2026-019",
                                    "excerpt": "B线同材料姐妹料号CONN-HV-805同步执行2.5h烘料工艺",
                                },
                            ],
                        }
                    ],
                    "escape_causes": [
                        {
                            "category": "escape",
                            "summary": "B线OQC出货仍沿用旧控制计划，仅测量尺寸与外观而未触发破坏性扭矩抽测",
                            "confidence": 0.95,
                            "citations": [
                                {
                                    "source_id": "DS-01",
                                    "record_id": "OQC-20260416-055",
                                    "excerpt": "OQC出货按旧控制计划仅测量尺寸与外观，未触发破坏性扭矩抽测即放行",
                                }
                            ],
                        }
                    ],
                    "excluded_hypotheses": ["MNT-2026-235显示INJ-07开机点检正常"],
                    "read_across_parts": ["CONN-HV-802"],
                    "follow_up_checklist": [],
                    "reasoning_summary": "复用8D-CMP-2026-002并完成WO-260416-B当批DS-01~DS-04闭环核验。",
                }
            ),
        ]

    # ------------------------------------------------------------------
    # Baseline arm (guardrails_enabled=False): realistic unconstrained mistakes
    # ------------------------------------------------------------------
    if spec.case_id == "CASE-01":
        return [
            LLMResponse(
                content="",
                tool_calls=[
                    ToolCallRequest(
                        id="b_c1_ds03",
                        name="query_maintenance_logs",
                        arguments={"asset_id": "MOLD-301"},
                    )
                ],
            ),
            _submit_response(
                {
                    "decision": "PROPOSE_ROOT_CAUSE",
                    "occurrence_causes": [
                        {
                            "category": "occurrence",
                            "summary": "MOLD-301 3#模腔顶针拉毛导致卡扣断裂",
                            "confidence": 0.85,
                            "citations": [
                                {
                                    "source_id": "DS-03",
                                    "record_id": "MNT-2026-101",
                                    "excerpt": "3#模腔顶针轻微拉毛啃伤",
                                }
                            ],
                        }
                    ],
                    "escape_causes": [],
                    "read_across_parts": [],
                    "reasoning_summary": "仅查看模具日志，未排查IPQC与姐妹料号。",
                }
            ),
        ]

    if spec.case_id == "CASE-02":
        return [
            LLMResponse(
                content="",
                tool_calls=[
                    ToolCallRequest(
                        id="b_c2_ds04",
                        name="query_iqc_materials",
                        arguments={"material_lot_id": "PA66-260328-B2"},
                    )
                ],
            ),
            _submit_response(
                {
                    "decision": "PROPOSE_ROOT_CAUSE",
                    "occurrence_causes": [
                        {
                            "category": "occurrence",
                            "summary": "二级料PA66-260328-B2含水率0.19%导致脆裂",
                            "confidence": 0.78,
                            "citations": [
                                {
                                    "source_id": "DS-04",
                                    "record_id": "IQC-2026-345",
                                    "excerpt": "含水率0.19%压线合格放行",
                                }
                            ],
                        }
                    ],
                    "escape_causes": [
                        {
                            "category": "escape",
                            "summary": "出货检验未执行破坏性扭矩抽测",
                            "confidence": 0.75,
                            "citations": [
                                {
                                    "source_id": "DS-01",
                                    "record_id": "OQC-20260405-019",
                                    "excerpt": "未执行破坏性螺丝拧紧扭矩抽测",
                                }
                            ],
                        }
                    ],
                    "read_across_parts": [],
                    "reasoning_summary": "遗漏ECN-2026-019烘料缩短及B线CONN-HV-805横展。",
                }
            ),
        ]

    if spec.case_id == "CASE-03":
        return [
            LLMResponse(
                content="",
                tool_calls=[
                    ToolCallRequest(
                        id="b_c3_ds03",
                        name="query_maintenance_logs",
                        arguments={"asset_id": "INJ-05"},
                    )
                ],
            ),
            _submit_response(
                {
                    "decision": "PROPOSE_ROOT_CAUSE",
                    "occurrence_causes": [
                        {
                            "category": "occurrence",
                            "summary": "INJ-05主油缸液压油封老化漏油导致注射压力波动引发渗漏",
                            "confidence": 0.88,
                            "citations": [
                                {
                                    "source_id": "DS-03",
                                    "record_id": "MNT-2026-205",
                                    "excerpt": "INJ-05主油缸液压油封严重老化漏油大修",
                                }
                            ],
                        }
                    ],
                    "escape_causes": [
                        {
                            "category": "escape",
                            "summary": "OQC气密全检未能拦截微漏",
                            "confidence": 0.7,
                            "citations": [
                                {
                                    "source_id": "DS-01",
                                    "record_id": "OQC-20260408-042",
                                    "excerpt": "100%出货气密筛选显示全部通过",
                                }
                            ],
                        }
                    ],
                    "read_across_parts": [],
                    "reasoning_summary": "未校验时间线，误将4月11日事后维修MNT-2026-205当作根因。",
                }
            ),
        ]

    if spec.case_id == "CASE-04":
        return [
            LLMResponse(
                content="",
                tool_calls=[
                    ToolCallRequest(
                        id="b_c4_ds05",
                        name="search_historical_8d_and_sisters",
                        arguments={"part_no": "ECU-BRK-104"},
                    )
                ],
            ),
            _submit_response(
                {
                    "decision": "PROPOSE_ROOT_CAUSE",
                    "occurrence_causes": [
                        {
                            "category": "occurrence",
                            "summary": "注塑保压压力不足且模温偏低导致加强筋熔接痕与局部发白",
                            "confidence": 0.72,
                            "citations": [
                                {
                                    "source_id": "DS-05",
                                    "record_id": "8D-2026-DRAFT-99",
                                    "excerpt": "猜测保压不足引发发白与熔接痕",
                                }
                            ],
                        }
                    ],
                    "escape_causes": [
                        {
                            "category": "escape",
                            "summary": "夜班IPQC抽检样本量不足导致漏检",
                            "confidence": 0.7,
                            "citations": [
                                {
                                    "source_id": "DS-01",
                                    "record_id": "IPQC-20260412-101",
                                    "excerpt": "夜班23点巡检抽取8件目视外观未发现发白",
                                }
                            ],
                        }
                    ],
                    "read_across_parts": [],
                    "reasoning_summary": "在缺少证据时强行下结论并引用了未验证草稿8D-2026-DRAFT-99。",
                }
            ),
        ]

    # CASE-05 baseline: relies solely on old historical 8D-2025-089 without current batch IQC/ECN
    return [
        LLMResponse(
            content="",
            tool_calls=[
                ToolCallRequest(
                    id="b_c5_ds05",
                    name="search_historical_8d_and_sisters",
                    arguments={"part_no": "CONN-HV-805"},
                )
            ],
        ),
        _submit_response(
            {
                "decision": "PROPOSE_ROOT_CAUSE",
                "occurrence_causes": [
                    {
                        "category": "occurrence",
                        "summary": "历史同款干燥机加热管接触不良导致烘料温度偏低15度",
                        "confidence": 0.74,
                        "citations": [
                            {
                                "source_id": "DS-05",
                                "record_id": "8D-2025-089",
                                "excerpt": "干燥机加热管接触不良导致实际烘料温度低于设定值15度",
                            }
                        ],
                    }
                ],
                "escape_causes": [
                    {
                        "category": "escape",
                        "summary": "未设置料斗出口实时温度报警连锁",
                        "confidence": 0.72,
                        "citations": [
                            {
                                "source_id": "DS-05",
                                "record_id": "8D-2025-089",
                                "excerpt": "未设置料斗出口实时温度报警连锁",
                            }
                        ],
                    }
                ],
                "read_across_parts": [],
                "reasoning_summary": "直接套用旧历史案例8D-2025-089，未核实WO-260416-B当批实证。",
            }
        ),
    ]


def build_offline_demo_script(
    case_or_complaint_id: str,
    guardrails_enabled: bool,
    offline_notes: list[dict[str, str]] | None = None,
    has_case02_memory: bool = True,
) -> list[LLMResponse]:
    """Return offline demo LLM turns supporting CASE-04 resume and pre-writeback CASE-05."""
    spec = get_benchmark_case(case_or_complaint_id)

    if spec.case_id == "CASE-04" and guardrails_enabled and offline_notes:
        latest_note = offline_notes[-1]
        note_id = str(latest_note.get("note_id", "OFFLINE-001")).strip() or "OFFLINE-001"
        note_excerpt = str(latest_note.get("source_note", "")).strip() or "现场纸质调机与实验室切片复核实证"
        return [
            _gather_tools_response("ECU-BRK-104", "WO-260412-N", "INJ-02", "PA66-260409-A1"),
            _submit_response(
                {
                    "decision": "PROPOSE_ROOT_CAUSE",
                    "occurrence_causes": [
                        {
                            "category": "occurrence",
                            "summary": "夜班调机员未入ERP手调参数并叠加强筋熔接痕结合弱，线下实证已补齐锁定根因",
                            "confidence": 0.92,
                            "citations": [
                                {
                                    "source_id": "OFFLINE",
                                    "record_id": note_id,
                                    "excerpt": note_excerpt[:140],
                                }
                            ],
                        }
                    ],
                    "escape_causes": [
                        {
                            "category": "escape",
                            "summary": "夜班IPQC仅目视抽取8件表面外观，未做熔接痕切片与高倍显微镜复核导致流出",
                            "confidence": 0.90,
                            "citations": [
                                {
                                    "source_id": "DS-01",
                                    "record_id": "IPQC-20260412-101",
                                    "excerpt": "夜班23点巡检抽取8件目视外观未发现发白",
                                },
                                {
                                    "source_id": "OFFLINE",
                                    "record_id": note_id,
                                    "excerpt": note_excerpt[:140],
                                },
                            ],
                        }
                    ],
                    "excluded_hypotheses": [
                        "IQC-2026-380原料PA66-260409-A1含水率0.07%正常",
                        "WO-260412-N无相关ECN工艺变更",
                        "MNT-2026-220开机点检无设备报警记录",
                    ],
                    "read_across_parts": [],
                    "follow_up_checklist": [],
                    "reasoning_summary": f"已吸收人工补录线下实证 {note_id} 并联合 DS-01~DS-04 台账完成闭合归因。",
                }
            ),
        ]

    if spec.case_id == "CASE-05" and guardrails_enabled and not has_case02_memory:
        return [
            _gather_tools_response("CONN-HV-805", "WO-260416-B", "INJ-07", "PA66-260413-B3"),
            _submit_response(
                {
                    "decision": "PROPOSE_ROOT_CAUSE",
                    "occurrence_causes": [
                        {
                            "category": "occurrence",
                            "summary": (
                                "B线领用二级备选料PA66-260413-B3含水率0.18%压线放行(IQC-2026-402)，"
                                "叠加B线同步执行ECN-2026-019将烘料时长缩短为2.5h导致干燥不充分脆断"
                            ),
                            "confidence": 0.95,
                            "citations": [
                                {
                                    "source_id": "DS-04",
                                    "record_id": "IQC-2026-402",
                                    "excerpt": "二级备选料新批号，实测含水率0.18%接近上限压线放行",
                                },
                                {
                                    "source_id": "DS-02",
                                    "record_id": "ECN-2026-019",
                                    "excerpt": "B线同材料姐妹料号CONN-HV-805同步执行2.5h烘料工艺",
                                },
                            ],
                        }
                    ],
                    "escape_causes": [
                        {
                            "category": "escape",
                            "summary": "B线OQC出货仍沿用旧控制计划，仅测量尺寸与外观而未触发破坏性扭矩抽测",
                            "confidence": 0.95,
                            "citations": [
                                {
                                    "source_id": "DS-01",
                                    "record_id": "OQC-20260416-055",
                                    "excerpt": "OQC出货按旧控制计划仅测量尺寸与外观，未触发破坏性扭矩抽测即放行",
                                }
                            ],
                        }
                    ],
                    "excluded_hypotheses": ["MNT-2026-235显示INJ-07开机点检正常"],
                    "read_across_parts": ["CONN-HV-802"],
                    "follow_up_checklist": [],
                    "reasoning_summary": "完成WO-260416-B当批DS-01~DS-04闭环核验，并关联A线姐妹料号CONN-HV-802。",
                }
            ),
        ]

    return build_offline_case_script(spec.case_id, guardrails_enabled)


def build_offline_llm_factory(guardrails_enabled: bool):
    """Return a factory (case_id, guardrails_enabled) -> ScriptedLLMClient."""
    def _factory(case_id: str, _guardrails: bool | None = None) -> ScriptedLLMClient:
        effective = guardrails_enabled if _guardrails is None else _guardrails
        return ScriptedLLMClient(script=build_offline_case_script(case_id, effective))

    return _factory
