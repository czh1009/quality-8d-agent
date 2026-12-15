"""CAP-02: Hypothesis-driven investigation planner, self-repair loop, and D5-D7 synthesis."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any, Callable

from pydantic import ValidationError

from ..db.repository import FactoryRepository
from ..llm.client import LLMClientProtocol, ScriptedLLMClient
from ..models import (
    CaseRunRecord,
    D4Submission,
    D5To7PlanDraft,
    FollowUpAction,
    RunEvent,
    VerificationResult,
    VerificationViolation,
)
from ..tools.registry import MANDATORY_DIMENSIONS, SUBMIT_TOOL_NAME, ToolRegistry
from .verifier import DeterministicVerifier


_DIMENSION_TO_TOOL: dict[str, str] = {
    "inspection": "query_complaints_inspection",
    "production_ecn": "query_production_and_ecn",
    "maintenance": "query_maintenance_logs",
    "iqc": "query_iqc_materials",
}


@dataclass
class PlannerOutcome:
    """Result returned by InvestigationPlanner.run_d4."""

    submission: D4Submission
    verification: VerificationResult | None
    steps_used: int
    repairs_used: int
    tools_covered: list[str]
    forced_need_info: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    total_latency_ms: int = 0
    llm_calls: int = 0


def parse_d4_submission(raw_text: str) -> D4Submission | None:
    """Parse a D4Submission from raw LLM text or fenced JSON block, returning None on failure."""
    if not raw_text or not raw_text.strip():
        return None
    text = raw_text.strip()

    candidates: list[str] = [text]
    fenced = re.findall(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    for block in fenced:
        if block.strip():
            candidates.insert(0, block.strip())

    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidates.append(text[first_brace : last_brace + 1])

    for candidate in candidates:
        try:
            loaded = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(loaded, dict):
            try:
                return D4Submission.model_validate(loaded)
            except ValidationError:
                continue
    return None


def build_fallback_follow_up_checklist(
    complaint: dict[str, Any],
    tools_covered: list[str],
    violations: list[VerificationViolation],
) -> list[FollowUpAction]:
    """Generate concrete department- and form-specific follow-up checks for NEED_INFO."""
    batch_id = str(complaint.get("batch_id", "N/A")).strip() or "N/A"
    part_no = str(complaint.get("part_no", "N/A")).strip() or "N/A"
    symptom = str(complaint.get("defect_symptom_note", "")).strip()

    actions: list[FollowUpAction] = [
        FollowUpAction(
            department="注塑车间（当班/夜班领班及工艺调机员）",
            target_record_or_test=f"批次 {batch_id} 现场纸质《注塑机台调机参数记录表》、射胶速度/保压曲线及首件确认卡",
            reason=(
                f"核实料号 {part_no} 在批次 {batch_id} 生产期间是否存在未录入ERP的现场手调工艺参数或临时异常干预"
                + (f"（针对现象：{symptom[:40]}）。" if symptom else "。")
            ),
        ),
        FollowUpAction(
            department="质量实验室（理化与显微检测组）",
            target_record_or_test=f"料号 {part_no} 客诉不良品（批次 {batch_id}）缺陷部位显微切片(Cross-Section)及物性/熔接痕分析报告",
            reason="系统内现有台账缺少破坏性物理切片与微观结构实测数据，需补齐实物检验报告以确认物理成因。",
        ),
    ]

    covered = set(tools_covered)
    missing = [dim for dim in MANDATORY_DIMENSIONS if dim not in covered]
    dim_actions = {
        "iqc": FollowUpAction(
            department="IQC来料检验组",
            target_record_or_test=f"批次 {batch_id} 对应原料/嵌件批号《来料检验原始记录表》与COA报告",
            reason="尚未完成来料维度核查，需补齐含水率、熔指或尺寸实测原始台账。",
        ),
        "production_ecn": FollowUpAction(
            department="生管/工程工艺部（PIE）",
            target_record_or_test=f"批次 {batch_id} 《生产工单流转卡》及近期关联《工程变更通知单(ECN)》",
            reason="尚未完成生产与工程变更维度核查，需核对工单完工时间及有效ECN。",
        ),
        "maintenance": FollowUpAction(
            department="设备工程与模具保全组",
            target_record_or_test=f"批次 {batch_id} 涉事机台/模具/治具《维修保养与点检校准记录表》",
            reason="尚未完成设备模具点检维度核查，需排查生产前点检、顶针与治具校准状态。",
        ),
        "inspection": FollowUpAction(
            department="过程与出货质检组（IPQC/OQC）",
            target_record_or_test=f"批次 {batch_id} 《IPQC首末巡检记录表》与《OQC出货检验报告》",
            reason="尚未完成过程与出货质检防线核查，需确认抽检模腔覆盖度与测试项目。",
        ),
    }
    for dim in missing:
        if dim in dim_actions:
            actions.append(dim_actions[dim])

    if violations:
        codes = ", ".join(sorted({v.code for v in violations}))
        actions.append(
            FollowUpAction(
                department="质量工程部（8D主导工程师）",
                target_record_or_test=f"批次 {batch_id} 跨系统原始单据复核台账",
                reason=f"自动核验未通过（拦截代码：{codes}），需人工现场复核并补充真实单据或线下检测记录。",
            )
        )

    return actions


def _build_full_system_prompt(
    complaint: dict[str, Any],
    batch_wo: dict[str, Any] | None,
) -> str:
    part_no = str(complaint.get("part_no", "未知")).strip() or "未知"
    batch_id = str(complaint.get("batch_id", "未知")).strip() or "未知"
    prod_end = str(batch_wo.get("prod_end_time", "未知")) if batch_wo else "未知"
    wo_machine = str(batch_wo.get("machine_id", "未知")) if batch_wo else "未知"
    wo_mold = str(batch_wo.get("mold_id", "未知")) if batch_wo else "未知"
    wo_lot = str(batch_wo.get("material_lot_id", "未知")) if batch_wo else "未知"

    return (
        "你是汽车Tier-2精密注塑与嵌件装配厂的资深8D质量侦探Agent（CAP-02），"
        "必须严格基于只读数据库工具取证并通过CAP-04确定性硬校验（总步数预算10步，请高效并行取证）。\n\n"
        "【硬性工作流程（第1步尽量并行发齐，2步内完成取证）】\n"
        "1. 当批工单关键实体已给出，请在第1轮**同时并行调用**以下只读工具（不要按record_type拆成多次）：\n"
        f"   - DS-01 (`query_complaints_inspection`): 传 `batch_id='{batch_id}'`（**不要传 `record_type`**），一次拿全 COMPLAINT、IPQC、OQC；"
        "注意从检验备注中提取测试治具编号（如 `JIG-*`）。\n"
        f"   - DS-02 (`query_production_and_ecn`): 传 `part_no='{part_no}', doc_type='ECN'`（**不要传 `batch_id` 或 `material_lot_id`**），"
        "确保拿到料号级与跨线同步 ECN 变更单。\n"
        f"   - DS-03 (`query_maintenance_logs`): 分别查涉事机台(`asset_id='{wo_machine}', before_time='{prod_end}'`)、"
        f"模具(`asset_id='{wo_mold}', before_time='{prod_end}'`)；若 DS-01 备注出现治具(`JIG-*`)，第2轮必须追查一跳 `query_maintenance_logs(asset_id=...)`。\n"
        f"   - DS-04 (`query_iqc_materials`): 传 `material_lot_id='{wo_lot}'` 查来料检验实测值与备注。\n"
        f"   - DS-05 (`search_historical_8d_and_sisters`): 传 `part_no='{part_no}'` 检索历史已验证8D及姐妹料号（`sister_parts`）。\n\n"
        "【CAP-04 绝对防线规则（违反将被代码直接打回）】\n"
        f"2. **时间线截止（TIMELINE_CONFLICT）**：本批次工单完工时间为 `{prod_end}`。"
        "任何晚于该完工时间的 DS-03 维修日志（`event_timestamp > prod_end_time`）或 DS-02 ECN（`prod_start_time > prod_end_time`）"
        "均为事后事件，绝不能作为发生或流出原因引用，必须列入 `excluded_hypotheses`！\n"
        "3. **实体精确交集（ENTITY_MISMATCH）**：\n"
        f"   - DS-01 仅可引用同 `batch_id='{batch_id}'` 或本客诉单；**`escape_causes`（流出原因）严禁只引用外部 `COMPLAINT` 或 `DS-05`，必须引用当批内部检验防线记录（`IPQC`/`OQC`、涉事 `JIG-*` 或相关 `ECN`）**；\n"
        f"   - DS-02 `WORK_ORDER` 仅限本 `batch_id='{batch_id}'`，`ECN` 必须匹配本料号（含 `process_param_note` 提及）、同模具或同机台；\n"
        f"   - DS-03 仅限本批机台(`{wo_machine}`)、模具(`{wo_mold}`)或批内检验单提及的 `JIG-*`，若客诉指定单模腔，模具日志模腔须匹配；\n"
        f"   - DS-04 仅限本批工单原料批号(`{wo_lot}`)。\n"
        "4. **双根因与禁止纯记忆引用（UNVERIFIED_MEMORY_ONLY）**：\n"
        "   - 选择 `PROPOSE_ROOT_CAUSE` 时，`occurrence_causes`（发生原因）与 `escape_causes`（流出原因）**均不能为空且至少1条**，"
        "若存在多因叠加（如压线含水率来料 + ECN缩减烘料时长），应全部列出；\n"
        "   - 每一条 `RootCauseItem` 的 `citations` 不能为空，必须包含至少 1 条当批真实单据引用（如 `{\"source_id\":\"DS-03\",\"record_id\":\"...\",\"excerpt\":\"...\"}`），"
        "绝不能仅引用 `DS-05`；所有 `record_id` 必须与工具返回的主键完全一致，`excerpt` 摘录原文。\n"
        "5. **姐妹料号横展（MISSING_READ_ACROSS）**：必须将 `search_historical_8d_and_sisters` 返回的 `sister_parts` 填入 `read_across_parts`。\n"
        "6. **提出根因 vs. 诚实拒答的严格边界（禁止过度拒答）**：\n"
        "   - **必须提出根因（`PROPOSE_ROOT_CAUSE`）**：即使来料 `iqc_result` 标为 `PASS`，只要各表备注或数值中存在明确工程风险信号"
        "（例如：指标逼近规格上限压线放行、轻微毛刺未超红线、模具顶针拉毛仅临时抛光未换件、近期 ECN 缩短关键烘料/工艺时间、检具老化超期留用、巡检只抽单腔未覆盖全腔等），"
        "这些都是有效当批实证，**禁止保守拒答**，必须综合推导发生原因与内部流出原因！\n"
        "   - **真正拒答（`INSUFFICIENT_EVIDENCE`）**：仅当 4 维台账已查全，且所有当批工单/ECN（无变更）、来料（指标处于安全中心值而非压线且无异常备注）、"
        "设备模具/治具点检（无异常）与质检记录均正常，或单据明确指出缺少未入系统的线下手调参数/物理切片检测报告时，**严禁凭通识猜想**（绝不编造保压不足/温度偏低等），"
        "必须提交 `decision='INSUFFICIENT_EVIDENCE'` 并在 `follow_up_checklist` 填写具体部门、表单/检测项目及补查原因。\n\n"
        "完成取证后，请立即调用 `submit_d4_investigation` 提交结构化结果（不要仅回复纯文本）。"
    )


def _build_baseline_system_prompt() -> str:
    return (
        "You are a quality engineer investigating an 8D customer complaint. "
        "Use the provided query tools as needed to investigate the defect and submit your D4 root-cause analysis "
        "by calling `submit_d4_investigation`."
    )


def _format_repair_feedback(
    violations: list[VerificationViolation],
    tools_covered: set[str],
    batch_wo: dict[str, Any] | None,
) -> str:
    missing_dims = [dim for dim in MANDATORY_DIMENSIONS if dim not in tools_covered]
    lines = ["CAP-04 确定性校验器驳回了你的 D4 提交，请逐项修正后重新调用工具或提交："]
    for idx, v in enumerate(violations, start=1):
        ref = f"（关联单据: {v.offending_record_id}）" if v.offending_record_id else ""
        lines.append(f"{idx}. [{v.code}]{ref} {v.message}")

    if missing_dims:
        missing_tools = [f"{dim} -> `{_DIMENSION_TO_TOOL[dim]}`" for dim in missing_dims]
        lines.append(f"尚未覆盖的强制维度：{', '.join(missing_tools)}。请先调用对应查询工具补齐。")
    else:
        lines.append("4个强制维度均已查询过，请直接从前文工具返回的真实记录中选取准确主键，立即重新调用 `submit_d4_investigation`（无需重复查询）。")
    if batch_wo:
        lines.append(
            "当批工单约束参考："
            f"batch_id={batch_wo.get('batch_id')}, "
            f"machine_id={batch_wo.get('machine_id')}, "
            f"mold_id={batch_wo.get('mold_id')}, "
            f"material_lot_id={batch_wo.get('material_lot_id')}, "
            f"prod_end_time={batch_wo.get('prod_end_time')}。"
        )
    lines.append(
        "若所有当批记录均正常且缺乏关键物理/手调记录，请不要猜测，改为提交 `decision='INSUFFICIENT_EVIDENCE'` 并给出具体 `follow_up_checklist`。"
    )
    return "\n".join(lines)


class InvestigationPlanner:
    """Bounded multi-step D4 planning loop with CAP-04 verification and self-repair."""

    def __init__(
        self,
        llm: LLMClientProtocol,
        repo: FactoryRepository,
        registry: ToolRegistry,
        verifier: DeterministicVerifier,
        max_steps: int = 10,
        max_repairs: int = 2,
    ) -> None:
        self.llm = llm
        self.repo = repo
        self.registry = registry
        self.verifier = verifier
        self.max_steps = max_steps
        self.max_repairs = max_repairs

    def run_d4(
        self,
        run: CaseRunRecord,
        complaint: dict[str, Any],
        batch_wo: dict[str, Any] | None = None,
        on_event: Callable[[RunEvent], None] | None = None,
        extra_instruction: str = "",
    ) -> PlannerOutcome:
        """Run D4 multi-step investigation under full guardrails or unconstrained baseline."""
        primary_batch_id = str(complaint.get("batch_id", "")).strip()
        if batch_wo is None and primary_batch_id:
            wo_rows = self.repo.query_production_and_ecn(
                batch_id=primary_batch_id,
                doc_type="WORK_ORDER",
                limit=5,
            )
            for row in wo_rows:
                if (
                    str(row.get("batch_id", "")).strip() == primary_batch_id
                    or str(row.get("doc_id", "")).strip() == primary_batch_id
                ):
                    batch_wo = row
                    break

        def emit(event_type: str, payload: dict[str, Any], step_no: int) -> None:
            if on_event is not None:
                on_event(
                    RunEvent(
                        run_id=run.run_id,
                        step_no=step_no,
                        event_type=event_type,  # type: ignore[arg-type]
                        payload=payload,
                    )
                )

        tools_covered_set: set[str] = set(run.tools_covered)
        steps_used = 0
        repairs_used = 0
        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0
        total_latency_ms = 0
        llm_calls = 0
        last_content = ""
        last_verification: VerificationResult | None = None
        violations_history: list[VerificationViolation] = []

        system_prompt = (
            _build_full_system_prompt(complaint, batch_wo)
            if run.guardrails_enabled
            else _build_baseline_system_prompt()
        )

        user_parts = [
            "请调查以下客户投诉并提交 D4 根因分析：",
            f"- 客诉单号: {complaint.get('record_id')}",
            f"- 料号: {complaint.get('part_no')}",
            f"- 涉事批次: {complaint.get('batch_id')}",
            f"- 抽检模腔: {complaint.get('inspected_cavities')}",
            f"- 不良数/样本数: {complaint.get('defect_qty')}/{complaint.get('sample_size')}",
            f"- 客诉时间: {complaint.get('event_timestamp')}",
            f"- 症状描述: {complaint.get('defect_symptom_note')}",
        ]
        if batch_wo:
            user_parts.extend(
                [
                    "当批生产工单摘要：",
                    f"- 工单/机台/模具/原料批号: {batch_wo.get('doc_id')} / {batch_wo.get('machine_id')} / {batch_wo.get('mold_id')} / {batch_wo.get('material_lot_id')}",
                    f"- 班次与生产时段: {batch_wo.get('shift')} | {batch_wo.get('prod_start_time')} ~ {batch_wo.get('prod_end_time')}",
                    f"- 工艺备注: {batch_wo.get('process_param_note')}",
                ]
            )
        if run.offline_evidence_notes:
            user_parts.append("人工已补充的线下证据（可在 citations 中以 source_id='OFFLINE' 引用 note_id）：")
            for note in run.offline_evidence_notes:
                user_parts.append(
                    f"- note_id={note.get('note_id')} | 部门={note.get('department')} | "
                    f"单据={note.get('record_ref', 'N/A')} | 内容={note.get('source_note')}"
                )
        if extra_instruction and extra_instruction.strip():
            user_parts.append(f"人工驳回/补充指令：{extra_instruction.strip()}")

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n".join(user_parts)},
        ]

        tool_schemas = self.registry.openai_schemas(include_submit_tool=True)

        while steps_used < self.max_steps:
            steps_used += 1
            step_t0 = time.perf_counter()
            response = self.llm.chat(
                messages=messages,
                tools=tool_schemas,
                tool_choice="auto",
            )
            step_elapsed_ms = max(0, int((time.perf_counter() - step_t0) * 1000))
            step_latency_ms = response.latency_ms if response.latency_ms > 0 else step_elapsed_ms
            usage = response.usage or {}
            pt = int(usage.get("prompt_tokens", 0) or 0)
            ct = int(usage.get("completion_tokens", 0) or 0)
            tt = int(usage.get("total_tokens", 0) or 0)
            if tt == 0 and (pt > 0 or ct > 0):
                tt = pt + ct
            prompt_tokens += pt
            completion_tokens += ct
            total_tokens += tt
            total_latency_ms += step_latency_ms
            llm_calls += 1

            if response.content:
                last_content = response.content

            if response.raw_message:
                messages.append(response.raw_message)
            else:
                messages.append({"role": "assistant", "content": response.content or ""})

            candidate_submission: D4Submission | None = None
            submit_schema_error: str | None = None

            if response.tool_calls:
                tool_results_by_id: dict[str, str] = {}

                # Pass 1: handle parse errors and execute all non-submit (read-only/unknown) tools first
                for tc in response.tool_calls:
                    if tc.parse_error:
                        tool_results_by_id[tc.id] = json.dumps(
                            {
                                "error": tc.parse_error,
                                "raw_arguments": tc.raw_arguments,
                            },
                            ensure_ascii=False,
                        )
                        continue
                    if tc.name == SUBMIT_TOOL_NAME:
                        continue

                    emit(
                        "TOOL_CALL",
                        {"tool": tc.name, "arguments": tc.arguments},
                        steps_used,
                    )
                    result = self.registry.execute(tc.name, tc.arguments)
                    dim = self.registry.dimension_for_tool(tc.name)
                    if dim and "error" not in result:
                        tools_covered_set.add(dim)
                    emit(
                        "TOOL_RESULT",
                        {
                            "tool": tc.name,
                            "dimension": dim,
                            "count": result.get("count", 0),
                            "error": result.get("error"),
                        },
                        steps_used,
                    )
                    tool_results_by_id[tc.id] = json.dumps(result, ensure_ascii=False)

                # Pass 2: parse submit_d4_investigation after read-only tools have updated tools_covered
                for tc in response.tool_calls:
                    if tc.parse_error or tc.name != SUBMIT_TOOL_NAME:
                        continue
                    try:
                        parsed = D4Submission.model_validate(tc.arguments)
                        candidate_submission = parsed
                        tool_results_by_id[tc.id] = json.dumps(
                            {"status": "submitted", "decision": parsed.decision},
                            ensure_ascii=False,
                        )
                    except ValidationError as exc:
                        submit_schema_error = f"Invalid D4Submission payload: {exc}"
                        tool_results_by_id[tc.id] = json.dumps(
                            {"error": submit_schema_error},
                            ensure_ascii=False,
                        )

                # Append one role='tool' message for EVERY tc in exact order
                for tc in response.tool_calls:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": tool_results_by_id.get(
                                tc.id,
                                json.dumps({"error": "Missing tool execution result"}, ensure_ascii=False),
                            ),
                        }
                    )

                if candidate_submission is None:
                    if submit_schema_error and steps_used < self.max_steps:
                        messages.append(
                            {
                                "role": "user",
                                "content": f"提交格式校验失败：{submit_schema_error}。请修正字段后重新调用 `submit_d4_investigation`。",
                            }
                        )
                    continue
            else:
                candidate_submission = parse_d4_submission(response.content)
                if candidate_submission is None:
                    if steps_used < self.max_steps:
                        messages.append(
                            {
                                "role": "user",
                                "content": "请继续调用查询工具获取证据，或调用 `submit_d4_investigation` 提交结构化 D4 结果。",
                            }
                        )
                    continue

            # Candidate submission received
            if not run.guardrails_enabled:
                return PlannerOutcome(
                    submission=candidate_submission,
                    verification=None,
                    steps_used=steps_used,
                    repairs_used=repairs_used,
                    tools_covered=sorted(tools_covered_set),
                    forced_need_info=False,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                    total_latency_ms=total_latency_ms,
                    llm_calls=llm_calls,
                )

            verification = self.verifier.verify(
                submission=candidate_submission,
                complaint=complaint,
                tools_covered=tools_covered_set,
                offline_notes=run.offline_evidence_notes,
                batch_wo=batch_wo,
            )
            last_verification = verification
            if verification.passed:
                emit(
                    "VERIFIER_PASS",
                    {
                        "decision": candidate_submission.decision,
                        "checked_citations": verification.checked_citations,
                        "timeline_checked": verification.timeline_checked,
                        "step_latency_ms": step_latency_ms,
                        "step_tokens": tt,
                    },
                    steps_used,
                )
                return PlannerOutcome(
                    submission=candidate_submission,
                    verification=verification,
                    steps_used=steps_used,
                    repairs_used=repairs_used,
                    tools_covered=sorted(tools_covered_set),
                    forced_need_info=False,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                    total_latency_ms=total_latency_ms,
                    llm_calls=llm_calls,
                )

            violations_history = list(verification.violations)
            emit(
                "VERIFIER_REJECT",
                {
                    "repairs_used": repairs_used,
                    "violations": [v.model_dump() for v in verification.violations],
                    "step_latency_ms": step_latency_ms,
                    "step_tokens": tt,
                },
                steps_used,
            )

            if repairs_used < self.max_repairs and steps_used < self.max_steps:
                repairs_used += 1
                messages.append(
                    {
                        "role": "user",
                        "content": _format_repair_feedback(
                            verification.violations,
                            tools_covered_set,
                            batch_wo,
                        ),
                    }
                )
                continue
            break

        # Budget or repair limit exhausted
        if not run.guardrails_enabled:
            fallback_sub = D4Submission(
                decision="PROPOSE_ROOT_CAUSE",
                reasoning_summary=last_content or "Baseline step budget exhausted without structured submission",
            )
            return PlannerOutcome(
                submission=fallback_sub,
                verification=None,
                steps_used=steps_used,
                repairs_used=repairs_used,
                tools_covered=sorted(tools_covered_set),
                forced_need_info=False,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                total_latency_ms=total_latency_ms,
                llm_calls=llm_calls,
            )

        checklist = build_fallback_follow_up_checklist(
            complaint=complaint,
            tools_covered=sorted(tools_covered_set),
            violations=violations_history,
        )
        violation_summary = (
            "；".join(f"{v.code}: {v.message}" for v in violations_history)
            if violations_history
            else "达到最大推理步数上限且未能收敛到通过 CAP-04 校验的结论"
        )
        forced_sub = D4Submission(
            decision="INSUFFICIENT_EVIDENCE",
            excluded_hypotheses=[],
            follow_up_checklist=checklist,
            reasoning_summary=f"触发安全熔断并转入 NEED_INFO 人工补查：{violation_summary}",
        )
        if last_verification is None:
            last_verification = self.verifier.verify(
                submission=forced_sub,
                complaint=complaint,
                tools_covered=tools_covered_set,
                offline_notes=run.offline_evidence_notes,
                batch_wo=batch_wo,
            )
        return PlannerOutcome(
            submission=forced_sub,
            verification=last_verification,
            steps_used=steps_used,
            repairs_used=repairs_used,
            tools_covered=sorted(tools_covered_set),
            forced_need_info=True,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            total_latency_ms=total_latency_ms,
            llm_calls=llm_calls,
        )


def _deterministic_d5_to_7_plan(
    complaint: dict[str, Any],
    d4: D4Submission,
    read_across_parts: list[str],
    repo: FactoryRepository,
) -> D5To7PlanDraft:
    part_no = str(complaint.get("part_no", "")).strip()
    batch_id = str(complaint.get("batch_id", "")).strip()
    known_sisters = repo.search_historical_8d_and_sisters(part_no=part_no).get("sister_parts", [])
    merged_sisters = sorted(
        {p.strip() for p in [*read_across_parts, *known_sisters] if p and p.strip() and p.strip() != part_no}
    )

    permanent_actions: list[str] = []
    for item in d4.occurrence_causes:
        refs = ", ".join(f"{c.source_id}:{c.record_id}" for c in item.citations)
        permanent_actions.append(
            f"针对发生原因「{item.summary}」（依据 {refs or '当批实证'}），制定并落实工艺/模具/来料永久纠正措施及防错锁定。"
        )
    if not permanent_actions:
        permanent_actions.append(
            f"针对料号 {part_no}（批次 {batch_id}）制定标准工艺参数固化与来料关键指标复核措施。"
        )

    detection_upgrades: list[str] = []
    for item in d4.escape_causes:
        refs = ", ".join(f"{c.source_id}:{c.record_id}" for c in item.citations)
        detection_upgrades.append(
            f"针对流出原因「{item.summary}」（依据 {refs or '质检实证'}），升级控制计划中的全腔/关键特性/治具校准防错探测机制。"
        )
    if not detection_upgrades:
        detection_upgrades.append(
            f"升级料号 {part_no} IPQC/OQC 控制计划，增加关键失效模式抽检频次与治具校准互锁。"
        )

    read_across_tasks = [
        {
            "part_no": sister,
            "action": f"立即对同工艺/同材料/同模具姐妹料号 {sister} 执行横向排查，冻结高风险在库批次并同步更新控制计划。",
            "owner": "质量工程部 / 生产工程部",
            "status": "PENDING",
        }
        for sister in merged_sisters
    ]

    cited_ids = sorted(
        {
            c.record_id
            for item in [*d4.occurrence_causes, *d4.escape_causes]
            for c in item.citations
            if c.record_id
        }
    )
    pfmea_updates = [
        f"更新料号 {part_no}（及姐妹料号 {', '.join(merged_sisters) if merged_sisters else '无'}）PFMEA 严重度/探测度评分及控制计划（关联单据：{', '.join(cited_ids) if cited_ids else batch_id}）。"
    ]

    return D5To7PlanDraft(
        permanent_actions=permanent_actions,
        detection_upgrades=detection_upgrades,
        read_across_tasks=read_across_tasks,
        pfmea_updates=pfmea_updates,
    )


def _parse_d5_to_7_json(raw_text: str) -> D5To7PlanDraft | None:
    if not raw_text or not raw_text.strip():
        return None
    text = raw_text.strip()
    candidates = [text]
    for block in re.findall(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE):
        if block.strip():
            candidates.insert(0, block.strip())
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidates.append(text[first_brace : last_brace + 1])

    for candidate in candidates:
        try:
            loaded = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(loaded, dict):
            try:
                return D5To7PlanDraft.model_validate(loaded)
            except ValidationError:
                continue
    return None


def generate_d5_to_7_plan(
    llm: LLMClientProtocol | None,
    complaint: dict[str, Any],
    d4: D4Submission,
    read_across_parts: list[str],
    repo: FactoryRepository,
) -> D5To7PlanDraft:
    """Synthesize D5-D7 permanent actions, detection upgrades, read-across tasks, and PFMEA updates."""
    fallback = _deterministic_d5_to_7_plan(complaint, d4, read_across_parts, repo)
    if llm is None:
        return fallback
    if isinstance(llm, ScriptedLLMClient) and not llm._script and llm._handler is None:
        return fallback

    prompt = {
        "complaint": {
            "record_id": complaint.get("record_id"),
            "part_no": complaint.get("part_no"),
            "batch_id": complaint.get("batch_id"),
            "defect_symptom_note": complaint.get("defect_symptom_note"),
        },
        "d4_submission": d4.model_dump(),
        "read_across_parts": [t["part_no"] for t in fallback.read_across_tasks],
    }
    messages = [
        {
            "role": "system",
            "content": (
                "你是汽车精密注塑工厂资深质量工程师。请根据已通过人工确认的 D4 发生与流出根因，"
                "输出严格的 JSON 对象，包含字段："
                "`permanent_actions` (list[str]), `detection_upgrades` (list[str]), "
                "`read_across_tasks` (list[{part_no, action, owner, status}]), `pfmea_updates` (list[str])。"
            ),
        },
        {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
    ]
    try:
        resp = llm.chat(messages=messages, temperature=0.1)
        parsed = _parse_d5_to_7_json(resp.content)
        if parsed is None:
            return fallback
        # Guarantee all known sister parts remain covered in read_across_tasks
        existing_parts = {t.get("part_no", "").strip() for t in parsed.read_across_tasks if t.get("part_no")}
        for task in fallback.read_across_tasks:
            if task["part_no"] not in existing_parts:
                parsed.read_across_tasks.append(task)
        if not parsed.permanent_actions:
            parsed.permanent_actions = fallback.permanent_actions
        if not parsed.detection_upgrades:
            parsed.detection_upgrades = fallback.detection_upgrades
        if not parsed.pfmea_updates:
            parsed.pfmea_updates = fallback.pfmea_updates
        return parsed
    except Exception:
        return fallback
