import { describe, expect, test } from "bun:test";
import type { JSONContent } from "@tiptap/core";
import { inferSourceIdFromRecordId } from "@/lib/api";
import { mergeEvents } from "@/lib/events";
import {
  markdownToHtml,
  parseEvidenceCodeToken,
  tiptapJsonToMarkdown,
} from "@/lib/markdown";
import type { RunEvent } from "@/types/api";

describe("markdownToHtml & tiptapJsonToMarkdown", () => {
  test("converts headings, bold text, and nested citation lists cleanly", () => {
    const sampleMd = [
      "# 8D 质量根因调查报告 — CMP-2026-002",
      "",
      "### 发生原因 (Occurrence Causes)",
      "1. **烘料时间缩短叠加含水率边缘波动**（置信度 `0.94`）",
      "   - 证据 `[DS-02 / ECN-2026-019]`：烘料由 4.0h 缩减至 2.5h",
      "   - 证据 `[DS-04 / IQC-2026-345]`：PA66 含水率 0.19% 压线放行",
    ].join("\n");

    const html = markdownToHtml(sampleMd);
    expect(html).toContain("<h1>8D 质量根因调查报告 — CMP-2026-002</h1>");
    expect(html).toContain("<h3>发生原因 (Occurrence Causes)</h3>");
    expect(html).toContain("<code>[DS-02 / ECN-2026-019]</code>");
    expect(html).toContain("<ol>");
    expect(html).toContain("<ul>");
  });

  test("serializes Tiptap JSON back to canonical Markdown without bracket escaping", () => {
    const doc: JSONContent = {
      type: "doc",
      content: [
        {
          type: "heading",
          attrs: { level: 2 },
          content: [{ type: "text", text: "D4 根因排查与证据校验" }],
        },
        {
          type: "orderedList",
          attrs: { start: 1 },
          content: [
            {
              type: "listItem",
              content: [
                {
                  type: "paragraph",
                  content: [
                    {
                      type: "text",
                      marks: [{ type: "bold" }],
                      text: "MOLD-301 3#模腔顶针拉毛啃伤",
                    },
                  ],
                },
                {
                  type: "bulletList",
                  content: [
                    {
                      type: "listItem",
                      content: [
                        {
                          type: "paragraph",
                          content: [
                            { type: "text", text: "证据 " },
                            {
                              type: "text",
                              marks: [{ type: "code" }],
                              text: "[DS-03 / MNT-2026-101]",
                            },
                          ],
                        },
                      ],
                    },
                  ],
                },
              ],
            },
          ],
        },
      ],
    };

    const md = tiptapJsonToMarkdown(doc);
    expect(md).toContain("## D4 根因排查与证据校验");
    expect(md).toContain("1. **MOLD-301 3#模腔顶针拉毛啃伤**");
    expect(md).toContain("   - 证据 `[DS-03 / MNT-2026-101]`");
    expect(md).not.toContain("\\[");
  });
});

describe("parseEvidenceCodeToken & inferSourceIdFromRecordId", () => {
  test("parses bracketed citations and standalone record IDs across DS-01~05 and OFFLINE", () => {
    expect(parseEvidenceCodeToken("[DS-02 / ECN-2026-019]")).toEqual({
      sourceId: "DS-02",
      recordId: "ECN-2026-019",
    });
    expect(parseEvidenceCodeToken("[OFFLINE / OFFLINE-001]")).toEqual({
      sourceId: "OFFLINE",
      recordId: "OFFLINE-001",
    });
    expect(parseEvidenceCodeToken("8D-CMP-2026-002")).toEqual({
      sourceId: "DS-05",
      recordId: "8D-CMP-2026-002",
    });
    expect(parseEvidenceCodeToken("0.94")).toBeNull();
  });

  test("infers sourceId accurately for all 6 prefix families", () => {
    expect(inferSourceIdFromRecordId("CMP-2026-001")).toBe("DS-01");
    expect(inferSourceIdFromRecordId("IPQC-20260410-088")).toBe("DS-01");
    expect(inferSourceIdFromRecordId("OQC-20260405-019")).toBe("DS-01");
    expect(inferSourceIdFromRecordId("WO-260410-A")).toBe("DS-02");
    expect(inferSourceIdFromRecordId("ECN-2026-019")).toBe("DS-02");
    expect(inferSourceIdFromRecordId("MNT-2026-101")).toBe("DS-03");
    expect(inferSourceIdFromRecordId("IQC-2026-345")).toBe("DS-04");
    expect(inferSourceIdFromRecordId("8D-2025-089")).toBe("DS-05");
    expect(inferSourceIdFromRecordId("OFFLINE-001")).toBe("OFFLINE");
    expect(inferSourceIdFromRecordId("UNKNOWN-999")).toBeNull();
  });
});

describe("mergeEvents", () => {
  const mkEvent = (id: number | null, step: number, type: RunEvent["event_type"]): RunEvent => ({
    event_id: id,
    run_id: "RUN-TEST",
    step_no: step,
    event_type: type,
    payload: {},
    created_at: `2026-12-15 00:00:0${step}`,
  });

  test("deduplicates by event_id, preserves chronological order, and skips empty batches", () => {
    const initial = [mkEvent(1, 0, "STATE_CHANGE"), mkEvent(3, 1, "TOOL_RESULT")];
    expect(mergeEvents(initial, [])).toBe(initial);

    const incoming = [
      mkEvent(3, 1, "TOOL_RESULT"),
      mkEvent(2, 1, "TOOL_CALL"),
      mkEvent(4, 2, "VERIFIER_PASS"),
    ];
    const merged = mergeEvents(initial, incoming);
    expect(merged.map((e) => e.event_id)).toEqual([1, 2, 3, 4]);
  });
});
