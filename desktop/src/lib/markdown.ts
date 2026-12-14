import type { JSONContent } from "@tiptap/core";
import { inferSourceIdFromRecordId } from "@/lib/api";
import type { SourceId } from "@/types/api";

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatInlineMarkdownToHtml(text: string): string {
  const codeTokens: string[] = [];
  const withPlaceholders = text.replace(/`([^`\n]+)`/g, (_match, code: string) => {
    const idx = codeTokens.length;
    codeTokens.push(`<code>${escapeHtml(code)}</code>`);
    return `\u0000CODE${idx}\u0000`;
  });

  let html = escapeHtml(withPlaceholders);
  html = html.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/__([^_\n]+)__/g, "<strong>$1</strong>");
  html = html.replace(/~~([^~\n]+)~~/g, "<s>$1</s>");
  html = html.replace(/(^|[^\*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>");

  return html.replace(/\u0000CODE(\d+)\u0000/g, (_m, idxStr: string) => {
    const idx = Number(idxStr);
    return codeTokens[idx] ?? "";
  });
}

interface ListFrame {
  type: "ul" | "ol";
  indent: number;
  liOpen: boolean;
}

/**
 * Deterministically convert 8D report Markdown into clean HTML for Tiptap StarterKit.
 * Preserves nested lists (e.g., ordered root-cause items with bullet citation children)
 * and keeps inline `[DS-XX / RECORD_ID]` code spans intact.
 */
export function markdownToHtml(markdown: string): string {
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  const out: string[] = [];
  const listStack: ListFrame[] = [];
  let inCodeBlock = false;
  let codeLines: string[] = [];
  let blockquoteOpen = false;

  const closeTopLi = (frame: ListFrame) => {
    if (frame.liOpen) {
      out.push("</li>");
      frame.liOpen = false;
    }
  };

  const closeListsToIndent = (targetIndent: number) => {
    while (listStack.length > 0 && listStack[listStack.length - 1].indent > targetIndent) {
      const top = listStack.pop()!;
      closeTopLi(top);
      out.push(`</${top.type}>`);
    }
  };

  const closeAllLists = () => {
    closeListsToIndent(-1);
  };

  const closeBlockquote = () => {
    if (blockquoteOpen) {
      out.push("</blockquote>");
      blockquoteOpen = false;
    }
  };

  for (const rawLine of lines) {
    const line = rawLine;
    const trimmed = line.trim();

    if (inCodeBlock) {
      if (trimmed.startsWith("```")) {
        out.push(`<pre><code>${escapeHtml(codeLines.join("\n"))}</code></pre>`);
        inCodeBlock = false;
        codeLines = [];
      } else {
        codeLines.push(line);
      }
      continue;
    }

    if (trimmed.startsWith("```")) {
      closeBlockquote();
      closeAllLists();
      inCodeBlock = true;
      codeLines = [];
      continue;
    }

    if (trimmed === "") {
      closeBlockquote();
      continue;
    }

    if (/^(?:-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      closeBlockquote();
      closeAllLists();
      out.push("<hr>");
      continue;
    }

    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      closeBlockquote();
      closeAllLists();
      const level = headingMatch[1].length;
      out.push(`<h${level}>${formatInlineMarkdownToHtml(headingMatch[2].trim())}</h${level}>`);
      continue;
    }

    const quoteMatch = trimmed.match(/^>\s?(.*)$/);
    if (quoteMatch) {
      closeAllLists();
      if (!blockquoteOpen) {
        out.push("<blockquote>");
        blockquoteOpen = true;
      }
      out.push(`<p>${formatInlineMarkdownToHtml(quoteMatch[1])}</p>`);
      continue;
    }

    closeBlockquote();

    const ulMatch = line.match(/^(\s*)[-*]\s+(.+)$/);
    const olMatch = line.match(/^(\s*)\d+\.\s+(.+)$/);
    if (ulMatch || olMatch) {
      const indent = (ulMatch ? ulMatch[1] : olMatch![1]).replace(/\t/g, "  ").length;
      const listType: "ul" | "ol" = ulMatch ? "ul" : "ol";
      const content = (ulMatch ? ulMatch[2] : olMatch![2]).trim();

      closeListsToIndent(indent);

      let currentTop = listStack[listStack.length - 1];
      if (!currentTop || indent > currentTop.indent) {
        out.push(`<${listType}>`);
        currentTop = { type: listType, indent, liOpen: false };
        listStack.push(currentTop);
      } else if (currentTop.type !== listType) {
        const popped = listStack.pop()!;
        closeTopLi(popped);
        out.push(`</${popped.type}>`);
        out.push(`<${listType}>`);
        currentTop = { type: listType, indent, liOpen: false };
        listStack.push(currentTop);
      } else {
        closeTopLi(currentTop);
      }

      out.push(`<li><p>${formatInlineMarkdownToHtml(content)}</p>`);
      currentTop.liOpen = true;
      continue;
    }

    closeAllLists();
    out.push(`<p>${formatInlineMarkdownToHtml(trimmed)}</p>`);
  }

  if (inCodeBlock) {
    out.push(`<pre><code>${escapeHtml(codeLines.join("\n"))}</code></pre>`);
  }
  closeBlockquote();
  closeAllLists();

  return out.length > 0 ? out.join("\n") : "<p></p>";
}

function serializeTextNode(node: JSONContent): string {
  const raw = node.text ?? "";
  if (!raw) return "";

  const marks = node.marks ?? [];
  const hasCode = marks.some((m) => m.type === "code");
  if (hasCode) {
    return `\`${raw}\``;
  }

  let out = raw;
  const hasBold = marks.some((m) => m.type === "bold");
  const hasItalic = marks.some((m) => m.type === "italic");
  const hasStrike = marks.some((m) => m.type === "strike");

  if (hasStrike) out = `~~${out}~~`;
  if (hasItalic) out = `*${out}*`;
  if (hasBold) out = `**${out}**`;
  return out;
}

function serializeInlineContent(nodes?: JSONContent[]): string {
  if (!nodes || nodes.length === 0) return "";
  return nodes
    .map((child) => {
      if (child.type === "text") return serializeTextNode(child);
      if (child.type === "hardBreak") return "  \n";
      return serializeInlineContent(child.content);
    })
    .join("");
}

function serializeListItem(
  item: JSONContent,
  prefix: string,
  indentLevel: number,
): string[] {
  const indent = "   ".repeat(indentLevel);
  const children = item.content ?? [];
  const lines: string[] = [];

  if (children.length === 0) {
    lines.push(`${indent}${prefix}`);
    return lines;
  }

  let firstWritten = false;
  for (const child of children) {
    if (child.type === "paragraph") {
      const text = serializeInlineContent(child.content);
      if (!firstWritten) {
        lines.push(`${indent}${prefix}${text}`);
        firstWritten = true;
      } else if (text) {
        lines.push(`${indent}   ${text}`);
      }
    } else if (child.type === "bulletList") {
      if (!firstWritten) {
        lines.push(`${indent}${prefix}`);
        firstWritten = true;
      }
      lines.push(...serializeList(child, "ul", indentLevel + 1));
    } else if (child.type === "orderedList") {
      if (!firstWritten) {
        lines.push(`${indent}${prefix}`);
        firstWritten = true;
      }
      lines.push(...serializeList(child, "ol", indentLevel + 1));
    } else {
      const fallback = serializeInlineContent(child.content);
      if (!firstWritten) {
        lines.push(`${indent}${prefix}${fallback}`);
        firstWritten = true;
      } else if (fallback) {
        lines.push(`${indent}   ${fallback}`);
      }
    }
  }

  return lines;
}

function serializeList(
  listNode: JSONContent,
  kind: "ul" | "ol",
  indentLevel: number,
): string[] {
  const start =
    typeof listNode.attrs?.start === "number" ? listNode.attrs.start : 1;
  const items = listNode.content ?? [];
  const lines: string[] = [];
  items.forEach((item, index) => {
    const prefix = kind === "ol" ? `${start + index}. ` : "- ";
    lines.push(...serializeListItem(item, prefix, indentLevel));
  });
  return lines;
}

/**
 * Serialize Tiptap StarterKit ProseMirror JSON back into clean canonical 8D Markdown
 * without escaping `[` or `]` inside citation badges.
 */
export function tiptapJsonToMarkdown(doc: JSONContent): string {
  const blocks = doc.content ?? [];
  const sections: string[] = [];

  for (const node of blocks) {
    switch (node.type) {
      case "heading": {
        const levelRaw = node.attrs?.level;
        const level =
          typeof levelRaw === "number" ? Math.min(4, Math.max(1, levelRaw)) : 1;
        const text = serializeInlineContent(node.content).trim();
        sections.push(`${"#".repeat(level)} ${text}`);
        break;
      }
      case "paragraph": {
        const text = serializeInlineContent(node.content);
        if (text.trim().length > 0) {
          sections.push(text);
        }
        break;
      }
      case "bulletList": {
        const lines = serializeList(node, "ul", 0);
        if (lines.length > 0) sections.push(lines.join("\n"));
        break;
      }
      case "orderedList": {
        const lines = serializeList(node, "ol", 0);
        if (lines.length > 0) sections.push(lines.join("\n"));
        break;
      }
      case "blockquote": {
        const inner = (node.content ?? [])
          .map((child) => serializeInlineContent(child.content))
          .filter((s) => s.trim().length > 0)
          .map((s) => `> ${s}`);
        if (inner.length > 0) sections.push(inner.join("\n"));
        break;
      }
      case "codeBlock": {
        const lang =
          typeof node.attrs?.language === "string" ? node.attrs.language : "";
        const codeText = (node.content ?? [])
          .map((child) => child.text ?? "")
          .join("");
        sections.push(`\`\`\`${lang}\n${codeText}\n\`\`\``);
        break;
      }
      case "horizontalRule": {
        sections.push("---");
        break;
      }
      default: {
        const fallback = serializeInlineContent(node.content);
        if (fallback.trim().length > 0) sections.push(fallback);
      }
    }
  }

  return sections.join("\n\n").trim();
}

/**
 * Parse inline code spans like `[DS-03 / MNT-2026-101]` or standalone record IDs (`ECN-2026-019`)
 * into `(sourceId, recordId)` so Markdown preview renders interactive EvidenceChips.
 */
export function parseEvidenceCodeToken(
  raw: string,
): { sourceId: SourceId; recordId: string } | null {
  const cleaned = raw.trim();
  if (!cleaned) return null;

  const bracketMatch = cleaned.match(
    /^\[?(DS-0[1-5]|OFFLINE)\s*\/\s*([A-Za-z0-9_-]+)\]?$/i,
  );
  if (bracketMatch) {
    const sourceUpper = bracketMatch[1].toUpperCase() as SourceId;
    return {
      sourceId: sourceUpper,
      recordId: bracketMatch[2],
    };
  }

  if (/^[A-Za-z0-9_-]+$/.test(cleaned)) {
    const inferred = inferSourceIdFromRecordId(cleaned);
    if (inferred) {
      return {
        sourceId: inferred,
        recordId: cleaned,
      };
    }
  }

  return null;
}
