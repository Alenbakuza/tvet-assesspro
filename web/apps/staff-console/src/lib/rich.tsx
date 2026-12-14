import { cx } from "@assess/utils";
import { Bold, Italic, List, ListOrdered, Subscript, Superscript, Underline } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";

/** Show server-sanitised HTML (stems, options, memos, answers). The API cleans every HTML field with nh3. */
export function Html({ html, className }: { html: string | null | undefined; className?: string }) {
  return <div className={cx("rich", className)} dangerouslySetInnerHTML={{ __html: html ?? "" }} />;
}

const TOOLS: Array<{ cmd: string; icon: ReactNode; label: string }> = [
  { cmd: "bold", icon: <Bold className="size-4" />, label: "Bold" },
  { cmd: "italic", icon: <Italic className="size-4" />, label: "Italic" },
  { cmd: "underline", icon: <Underline className="size-4" />, label: "Underline" },
  { cmd: "superscript", icon: <Superscript className="size-4" />, label: "Superscript" },
  { cmd: "subscript", icon: <Subscript className="size-4" />, label: "Subscript" },
  { cmd: "insertUnorderedList", icon: <List className="size-4" />, label: "Bulleted list" },
  { cmd: "insertOrderedList", icon: <ListOrdered className="size-4" />, label: "Numbered list" },
];

/**
 * A small rich-text editor for item stems and memos. It keeps to the tags the API allows
 * (formatting, lists, super/subscript), so what the author sees is what the candidate sees.
 */
export function RichText({
  value, onChange, id, label, minRows = 4, compact = false, placeholder, invalid, describedBy,
}: {
  value: string; onChange: (html: string) => void; id?: string; label: string; minRows?: number; compact?: boolean;
  placeholder?: string; invalid?: boolean; describedBy?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  // Only push outside changes into the DOM; typing updates state without resetting the caret.
  useEffect(() => {
    const el = ref.current;
    if (el && el.innerHTML !== value) el.innerHTML = value;
  }, [value]);
  const emit = () => {
    const html = ref.current?.innerHTML ?? "";
    onChange(html === "<br>" ? "" : html);
  };
  return (
    <div className={cx(
      "rounded-[var(--radius-control)] border bg-surface focus-within:ring-2 focus-within:ring-primary/40",
      invalid ? "border-danger" : "border-border-strong",
    )}>
      {!compact && (
        <div role="toolbar" aria-label={`${label} formatting`} className="flex flex-wrap gap-0.5 border-b border-border px-1.5 py-1">
          {TOOLS.map((t) => (
            <button key={t.cmd} type="button" title={t.label} aria-label={t.label}
              onMouseDown={(e) => { e.preventDefault(); document.execCommand(t.cmd); emit(); }}
              className="grid size-8 place-items-center rounded-md text-muted hover:bg-surface-muted hover:text-text">
              {t.icon}
            </button>
          ))}
        </div>
      )}
      <div
        ref={ref} id={id} role="textbox" aria-multiline="true" aria-label={label} aria-invalid={invalid || undefined}
        aria-describedby={describedBy} contentEditable suppressContentEditableWarning data-placeholder={placeholder}
        onInput={emit} onBlur={emit}
        onPaste={(e) => { e.preventDefault(); document.execCommand("insertText", false, e.clipboardData.getData("text/plain")); }}
        className="rich px-3 py-2 text-base"
        style={{ minHeight: `${minRows * 1.6 + 1}rem` }}
      />
    </div>
  );
}
