import { useEffect, useRef, useState } from "react";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import {
  Bold,
  Code,
  Copy,
  Download,
  Eye,
  FileText,
  Heading1,
  Heading2,
  Heading3,
  Italic,
  List,
  ListOrdered,
  Pencil,
  Printer,
  Quote,
  Redo2,
  RotateCcw,
  Undo2,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { EvidenceChip } from "@/components/workbench/EvidenceChip";
import {
  markdownToHtml,
  parseEvidenceCodeToken,
  tiptapJsonToMarkdown,
} from "@/lib/markdown";
import { cn } from "@/lib/utils";
import type { CaseRunRecord, SourceId } from "@/types/api";

type ReportViewMode = "editor" | "preview" | "source";

export interface ReportEditorPanelProps {
  run: CaseRunRecord;
  value: string;
  isDirty: boolean;
  editable: boolean;
  onChange: (nextMarkdown: string) => void;
  onReset: () => void;
  onInspect: (sourceId: SourceId, recordId: string) => void;
}

interface ToolbarButtonProps {
  title: string;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}

function ToolbarButton({
  title,
  active,
  disabled,
  onClick,
  children,
}: ToolbarButtonProps) {
  return (
    <button
      type="button"
      title={title}
      disabled={disabled}
      onClick={onClick}
      className={cn(
        "inline-flex h-7 w-7 items-center justify-center rounded border text-xs transition-colors cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed",
        active
          ? "border-blueprint/40 bg-blueprint/12 text-blueprint"
          : "border-transparent text-muted-ink hover:bg-paper hover:text-ink",
      )}
    >
      {children}
    </button>
  );
}

export function ReportEditorPanel({
  run,
  value,
  isDirty,
  editable,
  onChange,
  onReset,
  onInspect,
}: ReportEditorPanelProps) {
  const [mode, setMode] = useState<ReportViewMode>(() =>
    editable ? "editor" : "preview",
  );
  const [copied, setCopied] = useState(false);

  const suppressUpdateRef = useRef(false);
  const lastEmittedRef = useRef(value);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  useEffect(() => {
    setMode(editable ? "editor" : "preview");
  }, [run.run_id, editable]);

  const editor = useEditor({
    extensions: [StarterKit],
    content: markdownToHtml(value),
    editable,
    onUpdate: ({ editor: instance }) => {
      if (suppressUpdateRef.current) return;
      const nextMd = tiptapJsonToMarkdown(instance.getJSON());
      lastEmittedRef.current = nextMd;
      onChangeRef.current(nextMd);
    },
  });

  useEffect(() => {
    if (!editor) return;
    editor.setEditable(editable);
  }, [editor, editable]);

  useEffect(() => {
    if (!editor) return;
    if (value === lastEmittedRef.current) return;
    suppressUpdateRef.current = true;
    try {
      lastEmittedRef.current = value;
      editor.commands.setContent(markdownToHtml(value), { emitUpdate: false });
    } finally {
      suppressUpdateRef.current = false;
    }
  }, [editor, value]);

  const handleCopy = async () => {
    if (!value) return;
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard fallback ignored
    }
  };

  const handleDownloadMarkdown = () => {
    if (!value) return;
    const blob = new Blob([value], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${run.complaint_id}_${run.run_id}_8D.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handlePrintPdf = () => {
    if (!value) return;
    if (mode !== "preview") {
      setMode("preview");
      requestAnimationFrame(() => {
        setTimeout(() => window.print(), 80);
      });
      return;
    }
    window.print();
  };

  return (
    <Card className="border-rule print-report-surface">
      <CardHeader className="border-b border-rule/80 py-3 space-y-2.5 no-print">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle className="flex items-center gap-2 text-xs">
              <FileText className="h-4 w-4 text-blueprint" />
              <span>8D 质量调查报告编辑器</span>
            </CardTitle>
            <Badge variant={editable ? "blueprint" : "neutral"} className="font-mono">
              {editable ? "Gate 2/3 可人工修订" : `${run.state} 只读`}
            </Badge>
            {isDirty && (
              <Badge variant="amber" className="font-mono">
                未提交修订
              </Badge>
            )}
            {run.human_edited_markdown && !isDirty && (
              <Badge variant="forest" className="font-mono">
                已持久化人工修订
              </Badge>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {isDirty && editable && (
              <Button size="sm" variant="outline" onClick={onReset}>
                <RotateCcw className="h-3.5 w-3.5" />
                重置草稿
              </Button>
            )}
            <Button size="sm" variant="outline" onClick={() => void handleCopy()}>
              <Copy className="h-3.5 w-3.5" />
              {copied ? "已复制" : "复制 Markdown"}
            </Button>
            <Button size="sm" variant="outline" onClick={handleDownloadMarkdown}>
              <Download className="h-3.5 w-3.5" />
              导出 .md
            </Button>
            <Button size="sm" variant="outline" onClick={handlePrintPdf}>
              <Printer className="h-3.5 w-3.5" />
              打印 / 导出 PDF
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex items-center rounded-md border border-rule bg-paper p-0.5">
            {(
              [
                { id: "editor", label: "Tiptap 富文本编辑", icon: Pencil },
                { id: "preview", label: "白箱预览 · 溯源", icon: Eye },
                { id: "source", label: "Markdown 原文", icon: Code },
              ] as const
            ).map((tab) => {
              const Icon = tab.icon;
              const active = mode === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setMode(tab.id)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer",
                    active
                      ? "bg-surface text-ink shadow-xs"
                      : "text-muted-ink hover:text-ink",
                  )}
                >
                  <Icon className="h-3 w-3" />
                  {tab.label}
                </button>
              );
            })}
          </div>

          {mode === "editor" && editable && editor && (
            <div className="flex flex-wrap items-center gap-0.5 rounded-md border border-rule bg-surface px-1 py-0.5">
              <ToolbarButton
                title="一级标题 H1"
                active={editor.isActive("heading", { level: 1 })}
                onClick={() => editor.chain().focus().toggleHeading({ level: 1 }).run()}
              >
                <Heading1 className="h-3.5 w-3.5" />
              </ToolbarButton>
              <ToolbarButton
                title="二级标题 H2"
                active={editor.isActive("heading", { level: 2 })}
                onClick={() => editor.chain().focus().toggleHeading({ level: 2 }).run()}
              >
                <Heading2 className="h-3.5 w-3.5" />
              </ToolbarButton>
              <ToolbarButton
                title="三级标题 H3"
                active={editor.isActive("heading", { level: 3 })}
                onClick={() => editor.chain().focus().toggleHeading({ level: 3 }).run()}
              >
                <Heading3 className="h-3.5 w-3.5" />
              </ToolbarButton>
              <span className="mx-1 h-4 w-px bg-rule" />
              <ToolbarButton
                title="加粗"
                active={editor.isActive("bold")}
                onClick={() => editor.chain().focus().toggleBold().run()}
              >
                <Bold className="h-3.5 w-3.5" />
              </ToolbarButton>
              <ToolbarButton
                title="斜体"
                active={editor.isActive("italic")}
                onClick={() => editor.chain().focus().toggleItalic().run()}
              >
                <Italic className="h-3.5 w-3.5" />
              </ToolbarButton>
              <ToolbarButton
                title="行内代码"
                active={editor.isActive("code")}
                onClick={() => editor.chain().focus().toggleCode().run()}
              >
                <Code className="h-3.5 w-3.5" />
              </ToolbarButton>
              <span className="mx-1 h-4 w-px bg-rule" />
              <ToolbarButton
                title="无序列表"
                active={editor.isActive("bulletList")}
                onClick={() => editor.chain().focus().toggleBulletList().run()}
              >
                <List className="h-3.5 w-3.5" />
              </ToolbarButton>
              <ToolbarButton
                title="有序列表"
                active={editor.isActive("orderedList")}
                onClick={() => editor.chain().focus().toggleOrderedList().run()}
              >
                <ListOrdered className="h-3.5 w-3.5" />
              </ToolbarButton>
              <ToolbarButton
                title="引用块"
                active={editor.isActive("blockquote")}
                onClick={() => editor.chain().focus().toggleBlockquote().run()}
              >
                <Quote className="h-3.5 w-3.5" />
              </ToolbarButton>
              <span className="mx-1 h-4 w-px bg-rule" />
              <ToolbarButton
                title="撤销"
                disabled={!editor.can().undo()}
                onClick={() => editor.chain().focus().undo().run()}
              >
                <Undo2 className="h-3.5 w-3.5" />
              </ToolbarButton>
              <ToolbarButton
                title="重做"
                disabled={!editor.can().redo()}
                onClick={() => editor.chain().focus().redo().run()}
              >
                <Redo2 className="h-3.5 w-3.5" />
              </ToolbarButton>
            </div>
          )}
        </div>
      </CardHeader>

      <CardContent className="p-0">
        {mode === "editor" && (
          <ScrollArea className="h-[520px]">
            <div className="tiptap-doc p-5">
              <EditorContent editor={editor} />
            </div>
          </ScrollArea>
        )}

        {mode === "preview" && (
          <ScrollArea className="h-[520px] print-scroll-reset">
            <div className="forensic-prose p-5">
              <ReactMarkdown
                remarkPlugins={[remarkGfm, remarkMath]}
                rehypePlugins={[rehypeKatex]}
                components={{
                  code({ className, children, ...props }) {
                    const text = String(children).replace(/\n$/, "");
                    const isBlock =
                      Boolean(className?.includes("language-")) || text.includes("\n");
                    if (!isBlock) {
                      const citation = parseEvidenceCodeToken(text);
                      if (citation) {
                        return (
                          <EvidenceChip
                            sourceId={citation.sourceId}
                            recordId={citation.recordId}
                            onInspect={onInspect}
                            size="xs"
                            className="align-baseline mx-0.5"
                          />
                        );
                      }
                    }
                    return (
                      <code className={className} {...props}>
                        {children}
                      </code>
                    );
                  },
                }}
              >
                {value}
              </ReactMarkdown>
            </div>
          </ScrollArea>
        )}

        {mode === "source" &&
          (editable ? (
            <textarea
              value={value}
              onChange={(e) => onChange(e.target.value)}
              spellCheck={false}
              className="h-[520px] w-full resize-none border-0 bg-surface p-4 font-mono text-xs leading-relaxed text-ink focus:outline-none"
            />
          ) : (
            <ScrollArea className="h-[520px]">
              <pre className="p-4 font-mono text-xs leading-relaxed text-ink whitespace-pre-wrap">
                {value}
              </pre>
            </ScrollArea>
          ))}

        {editable && isDirty && (
          <div className="border-t border-amber-warn/30 bg-amber-warn/8 px-4 py-2 text-[11px] text-amber-warn no-print">
            当前修订已暂存：切回「人机协同门控」Tab 并点击{" "}
            <span className="font-semibold">
              {run.state === "GATE2_D4"
                ? "批准双根因并生成 D5–D7 计划"
                : "签发 8D 结案"}
            </span>{" "}
            时，将自动随审批请求提交 `edited_report_markdown` 持久化。
          </div>
        )}
      </CardContent>
    </Card>
  );
}
