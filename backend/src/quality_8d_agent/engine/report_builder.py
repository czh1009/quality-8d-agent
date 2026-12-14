"""Markdown 8D report builder for Tiptap rendering and Gate 2/3 human edits."""

from __future__ import annotations

from typing import Any

from ..models import CaseRunRecord, D5To7PlanDraft, RootCauseItem


def _format_cause_list(title: str, causes: list[RootCauseItem]) -> list[str]:
    lines = [f"### {title}"]
    if not causes:
        lines.append("- （暂无已确认条目）")
        return lines
    for idx, item in enumerate(causes, start=1):
        lines.append(f"{idx}. **{item.summary}**（置信度 `{item.confidence:.2f}`）")
        for cit in item.citations:
            note = f" — {cit.relevance_note}" if cit.relevance_note else ""
            lines.append(f"   - 证据 `[{cit.source_id} / {cit.record_id}]`：{cit.excerpt}{note}")
    return lines


def build_d5_to_7_markdown_section(
    plan: D5To7PlanDraft,
    read_across_parts: list[str] | None = None,
) -> str:
    """Render D5-D7 permanent corrective actions, detection upgrades, read-across, and PFMEA updates."""
    lines: list[str] = ["## D5-D7 永久纠正措施、防错升级与横展计划"]

    lines.append("### D5-D6 永久对策 (Permanent Corrective Actions)")
    if plan.permanent_actions:
        for action in plan.permanent_actions:
            lines.append(f"- {action}")
    else:
        lines.append("- （暂无）")

    lines.append("")
    lines.append("### 探测与防错升级 (Detection Upgrades)")
    if plan.detection_upgrades:
        for upgrade in plan.detection_upgrades:
            lines.append(f"- {upgrade}")
    else:
        lines.append("- （暂无）")

    lines.append("")
    lines.append("### D7 横展排查任务 (Read-Across Tasks)")
    if plan.read_across_tasks:
        for task in plan.read_across_tasks:
            part = task.get("part_no", "N/A")
            action = task.get("action", "")
            owner = task.get("owner", "质量工程")
            status = task.get("status", "PENDING")
            lines.append(f"- `{part}` | {action}（责任：{owner}，状态：{status}）")
    elif read_across_parts:
        for part in read_across_parts:
            lines.append(f"- `{part}` | 排查同工艺/同材料控制计划与在库批次")
    else:
        lines.append("- （暂无姐妹料号横展项）")

    lines.append("")
    lines.append("### PFMEA / 控制计划更新 (PFMEA Updates)")
    if plan.pfmea_updates:
        for upd in plan.pfmea_updates:
            lines.append(f"- {upd}")
    else:
        lines.append("- （暂无）")

    return "\n".join(lines)


def build_d8_markdown_section(run: CaseRunRecord) -> str:
    """Render D8 closure and verified DS-05 memory writeback section."""
    lines = ["## D8 结案与经验沉淀 (Closure & DS-05 Write-Back)"]
    if run.memory_written_case_id:
        lines.append(
            f"- 状态：已由人工在 Gate 3 签发结案，并已将脱敏因果模式回写至 `DS-05`：`{run.memory_written_case_id}`（`verified_by_human=True`）。"
        )
    else:
        lines.append(f"- 当前状态：`{run.state.value}`（尚未完成 Gate 3 人工签发与 DS-05 回写）。")
    return "\n".join(lines)


def build_report_markdown(
    run: CaseRunRecord,
    complaint: dict[str, Any] | None = None,
) -> str:
    """Render full 8D report Markdown suitable for Tiptap editing."""
    part_no = str(complaint.get("part_no", "")).strip() if complaint else ""
    if not part_no and run.d3_draft:
        part_no = run.d3_draft.part_no
    batch_id = str(complaint.get("batch_id", "")).strip() if complaint else ""
    if not batch_id and run.d3_draft:
        batch_id = run.d3_draft.primary_batch_id

    lines: list[str] = [
        f"# 8D 质量根因调查报告 — {run.complaint_id}",
        "",
        f"- **Run ID**: `{run.run_id}`",
        f"- **料号 / 涉事批次**: `{part_no or 'N/A'}` / `{batch_id or 'N/A'}`",
        f"- **当前状态**: `{run.state.value}`",
        f"- **护栏模式 (CAP-04)**: `{'启用 (full)' if run.guardrails_enabled else '关闭 (baseline)'}`",
        "",
        "## D1-D2 团队建档与问题描述 (5W2H)",
    ]

    if run.d3_draft:
        lines.append(run.d3_draft.problem_5w2h)
    elif complaint:
        lines.append(str(complaint.get("defect_symptom_note", "")))
    else:
        lines.append("（待建档）")

    lines.extend(["", "## D3 临时围堵措施 (24h Interim Containment)"])
    if run.d3_draft:
        batches = ", ".join(run.d3_draft.suspect_batches) or run.d3_draft.primary_batch_id
        lines.append(f"- **可疑隔离批次**: `{batches}`")
        lines.append(f"- **依据单据**: `{', '.join(run.d3_draft.evidence_ids)}`")
        for action in run.d3_draft.containment_actions:
            lines.append(f"- {action}")
    else:
        lines.append("- （暂无 D3 围堵草稿）")

    lines.extend(["", "## D4 根因排查与证据校验 (Root Cause Analysis)"])
    if run.d4_submission:
        d4 = run.d4_submission
        lines.append(f"- **D4 判定结论**: `{d4.decision}`")
        if d4.reasoning_summary:
            lines.append(f"- **排查综述**: {d4.reasoning_summary}")
        lines.append("")
        lines.extend(_format_cause_list("发生原因 (Occurrence Causes)", d4.occurrence_causes))
        lines.append("")
        lines.extend(_format_cause_list("流出原因 (Escape Causes)", d4.escape_causes))
        lines.append("")
        lines.append("### 已排除假设 (Excluded Hypotheses)")
        if d4.excluded_hypotheses:
            for hyp in d4.excluded_hypotheses:
                lines.append(f"- {hyp}")
        else:
            lines.append("- （无）")

        lines.append("")
        lines.append("### 同工艺姐妹料号横展提示 (Read-Across Parts)")
        if d4.read_across_parts:
            lines.append(f"- `{', '.join(d4.read_across_parts)}`")
        else:
            lines.append("- （无）")

        if d4.follow_up_checklist:
            lines.append("")
            lines.append("### 现场补查清单 (Follow-Up Checklist)")
            for item in d4.follow_up_checklist:
                lines.append(
                    f"- **[{item.department}]** `{item.target_record_or_test}` — {item.reason}"
                )
    else:
        lines.append("- （尚未执行 D4 排查）")

    if run.offline_evidence_notes:
        lines.extend(["", "### 人工补充线下证据 (Offline Evidence Notes)"])
        for note in run.offline_evidence_notes:
            lines.append(
                f"- `{note.get('note_id', '')}` [{note.get('department', '')}] "
                f"(参考单据: `{note.get('record_ref', 'N/A')}`)：{note.get('source_note', '')}"
            )

    lines.extend(["", "### CAP-04 确定性校验摘要"])
    if run.last_verification is not None:
        v = run.last_verification
        lines.append(
            f"- **校验结果**: `{'PASS' if v.passed else 'REJECT'}` | "
            f"核验引用数: `{v.checked_citations}` | 时间线核验数: `{v.timeline_checked}` | "
            f"已覆盖维度: `{', '.join(run.tools_covered)}`"
        )
        for viol in v.violations:
            ref = f" (`{viol.offending_record_id}`)" if viol.offending_record_id else ""
            lines.append(f"  - 拦截项 `{viol.code}`{ref}: {viol.message}")
    else:
        lines.append(
            f"- 未启用 CAP-04 校验器（或尚未校验）；已调用维度: `{', '.join(run.tools_covered)}`"
        )

    if run.d5_7_draft is not None:
        lines.append("")
        read_across = run.d4_submission.read_across_parts if run.d4_submission else []
        lines.append(build_d5_to_7_markdown_section(run.d5_7_draft, read_across_parts=read_across))

    lines.append("")
    lines.append(build_d8_markdown_section(run))
    return "\n".join(lines)
