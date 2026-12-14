import clsx from "clsx";
import { ArrowDown, ArrowUp, Bold, Check, Italic, List, ListOrdered } from "lucide-react";
import { useEffect, useRef, type ClipboardEvent } from "react";
import { Input, Select } from "./primitives";

/** Server-sanitised HTML (question stems, options). The API cleans all rich text with an allow-list. */
export function Html({ html, className }: { html: string | null | undefined; className?: string }) {
  return <div className={clsx("rich", className)} dangerouslySetInnerHTML={{ __html: html ?? "" }} />;
}

export interface AnswerOption { label: string; body_html: string }
export interface AnswerItem {
  id: string;
  item_type: string;
  options: AnswerOption[];
  matching?: { left: string[]; right: string[] } | null;
  blanks?: number | null;
  units?: string[] | null;
}
export type AnswerValue = Record<string, unknown> | null;

interface Props {
  item: AnswerItem;
  value: AnswerValue;
  onChange: (v: AnswerValue) => void;
  allowPaste?: boolean;
  disabled?: boolean;
  /** Labels already marked correct (practice feedback). */
  correct?: string[];
  onPasteBlocked?: () => void;
}

const optionBase = "flex min-h-14 w-full items-start gap-3 rounded-[var(--radius-control)] border-2 px-4 py-3 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/60 disabled:cursor-not-allowed";

/**
 * One answer control per item type, shared by the lab exam client and the practice mode in the
 * student app so a student practises on exactly the controls they will meet in the exam.
 * Answer shapes match the API: selected, order, pairs, value/unit, blanks, text, html.
 */
export function AnswerInput({ item, value, onChange, allowPaste = false, disabled, correct, onPasteBlocked }: Props) {
  const v = value ?? {};
  const blockPaste = (e: ClipboardEvent) => {
    if (allowPaste) return;
    e.preventDefault();
    onPasteBlocked?.();
  };
  switch (item.item_type) {
    case "mcq":
    case "mcq_single":
    case "true_false":
    case "mcq_multi": {
      const multi = item.item_type === "mcq_multi";
      const selected = (v.selected as string[] | undefined) ?? [];
      const toggle = (label: string) => {
        if (!multi) return onChange({ selected: [label] });
        const next = selected.includes(label) ? selected.filter((l) => l !== label) : [...selected, label];
        onChange(next.length ? { selected: next } : null);
      };
      return (
        <div role={multi ? "group" : "radiogroup"} aria-label={multi ? "Choose all that apply" : "Choose one answer"} className="flex flex-col gap-2">
          {multi && <p className="text-sm text-muted">Choose all that apply.</p>}
          {item.options.map((o) => {
            const on = selected.includes(o.label);
            const isCorrect = correct?.includes(o.label);
            return (
              <button key={o.label} type="button" role={multi ? "checkbox" : "radio"} aria-checked={on} disabled={disabled} onClick={() => toggle(o.label)}
                className={clsx(optionBase, on ? "border-primary bg-primary/8" : "border-border bg-surface hover:border-border-strong", isCorrect && "ring-2 ring-success")}>
                <span className={clsx("grid size-8 shrink-0 place-items-center text-sm font-semibold", multi ? "rounded-md" : "rounded-full", on ? "bg-primary text-white" : "border border-border-strong text-muted")}>
                  {on && multi ? <Check aria-hidden className="size-4" /> : o.label}
                </span>
                <Html html={o.body_html} className="min-w-0 flex-1 pt-1" />
              </button>
            );
          })}
        </div>
      );
    }
    case "ordering": {
      const order = (v.order as string[] | undefined) ?? item.options.map((o) => o.label);
      const byLabel = new Map(item.options.map((o) => [o.label, o]));
      const move = (i: number, d: number) => {
        const next = [...order];
        const j = i + d;
        if (j < 0 || j >= next.length) return;
        [next[i], next[j]] = [next[j]!, next[i]!];
        onChange({ order: next });
      };
      return (
        <ol aria-label="Put these in order" className="flex flex-col gap-2">
          {order.map((l, i) => (
            <li key={l} className="flex items-center gap-3 rounded-[var(--radius-control)] border border-border bg-surface px-3 py-2">
              <span className="grid size-8 shrink-0 place-items-center rounded-full bg-surface-muted text-sm font-semibold tabular-nums">{i + 1}</span>
              <Html html={byLabel.get(l)?.body_html} className="min-w-0 flex-1" />
              <span className="flex gap-1">
                <button type="button" disabled={disabled || i === 0} onClick={() => move(i, -1)} aria-label={`Move up, now ${i + 1}`} className="grid size-10 place-items-center rounded-md border border-border hover:bg-surface-muted disabled:opacity-40"><ArrowUp aria-hidden className="size-4" /></button>
                <button type="button" disabled={disabled || i === order.length - 1} onClick={() => move(i, 1)} aria-label={`Move down, now ${i + 1}`} className="grid size-10 place-items-center rounded-md border border-border hover:bg-surface-muted disabled:opacity-40"><ArrowDown aria-hidden className="size-4" /></button>
              </span>
            </li>
          ))}
          {!v.order && <li className="text-sm text-muted">Use the arrows to change the order. Your answer is saved once you move an item.</li>}
        </ol>
      );
    }
    case "matching": {
      const pairs = (v.pairs as Record<string, string> | undefined) ?? {};
      const m = item.matching ?? { left: [], right: [] };
      return (
        <div className="flex flex-col gap-2">
          {m.left.map((l) => (
            <label key={l} className="grid items-center gap-2 rounded-[var(--radius-control)] border border-border bg-surface p-3 sm:grid-cols-[1fr_minmax(0,260px)]">
              <span className="font-medium">{l}</span>
              <Select disabled={disabled} value={pairs[l] ?? ""} onChange={(e) => {
                const next = { ...pairs };
                if (e.target.value) next[l] = e.target.value; else delete next[l];
                onChange(Object.keys(next).length ? { pairs: next } : null);
              }}>
                <option value="">Choose a match…</option>
                {m.right.map((r) => <option key={r} value={r}>{r}</option>)}
              </Select>
            </label>
          ))}
        </div>
      );
    }
    case "numeric":
      return (
        <div className="flex flex-wrap items-center gap-2">
          <Input aria-label="Your answer" inputMode="decimal" className="w-48! text-lg tabular-nums" disabled={disabled} value={(v.value as string | undefined) ?? ""} onPaste={blockPaste}
            onChange={(e) => onChange(e.target.value || v.unit ? { value: e.target.value.replace(",", "."), unit: v.unit ?? null } : null)} />
          {item.units && item.units.length > 0 && (
            <Select aria-label="Unit" className="w-32!" disabled={disabled} value={(v.unit as string | undefined) ?? ""} onChange={(e) => onChange({ value: v.value ?? "", unit: e.target.value || null })}>
              <option value="">Unit…</option>
              {item.units.map((u) => <option key={u} value={u}>{u}</option>)}
            </Select>
          )}
        </div>
      );
    case "fill_blank": {
      const n = Math.max(1, item.blanks ?? 1);
      const blanks = (v.blanks as string[] | undefined) ?? Array.from({ length: n }, () => "");
      return (
        <div className="flex flex-col gap-2">
          {Array.from({ length: n }, (_, i) => (
            <label key={i} className="flex items-center gap-3"><span className="w-20 shrink-0 text-sm text-muted">Blank {i + 1}</span>
              <Input disabled={disabled} value={blanks[i] ?? ""} onPaste={blockPaste} onChange={(e) => {
                const next = [...blanks]; next[i] = e.target.value;
                onChange(next.some((b) => b.trim()) ? { blanks: next } : null);
              }} />
            </label>
          ))}
        </div>
      );
    }
    case "short":
      return <Input aria-label="Your answer" disabled={disabled} value={(v.text as string | undefined) ?? ""} onPaste={blockPaste} spellCheck={false} onChange={(e) => onChange(e.target.value ? { text: e.target.value } : null)} />;
    case "long":
    case "calculation":
    case "essay":
      return <Writer html={(v.html as string | undefined) ?? ""} disabled={disabled} onPaste={blockPaste} onChange={(html) => onChange(html.replace(/<[^>]*>|&nbsp;/g, "").trim() ? { html } : null)} />;
    default:
      return <p className="text-sm text-muted">This question type is answered on paper. Hand your answer sheet to the invigilator.</p>;
  }
}

/**
 * A small rich-text writer: bold, italic and lists, nothing that can carry formatting from elsewhere.
 * Spell-check and autocorrect are off, as in a paper exam.
 */
function Writer({ html, onChange, disabled, onPaste }: { html: string; onChange: (html: string) => void; disabled?: boolean; onPaste: (e: ClipboardEvent) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (ref.current && ref.current.innerHTML !== html && document.activeElement !== ref.current) ref.current.innerHTML = html;
  }, [html]);
  const cmd = (c: string) => {
    ref.current?.focus();
    document.execCommand(c);
    onChange(ref.current?.innerHTML ?? "");
  };
  const words = (ref.current?.innerText ?? html.replace(/<[^>]*>/g, " ")).trim().split(/\s+/).filter(Boolean).length;
  const tools = [["bold", Bold, "Bold"], ["italic", Italic, "Italic"], ["insertUnorderedList", List, "Bulleted list"], ["insertOrderedList", ListOrdered, "Numbered list"]] as const;
  return (
    <div className="overflow-hidden rounded-[var(--radius-control)] border border-border-strong bg-surface focus-within:ring-2 focus-within:ring-primary/50">
      <div className="flex items-center gap-1 border-b border-border bg-surface-muted px-2 py-1">
        {tools.map(([c, Icon, label]) => (
          <button key={c} type="button" disabled={disabled} onMouseDown={(e) => e.preventDefault()} onClick={() => cmd(c)} aria-label={label} title={label} className="grid size-9 place-items-center rounded-md text-muted hover:bg-surface hover:text-text"><Icon aria-hidden className="size-4" /></button>
        ))}
        <span className="ml-auto pr-2 text-xs tabular-nums text-subtle" aria-live="polite">{words} {words === 1 ? "word" : "words"}</span>
      </div>
      <div ref={ref} role="textbox" aria-multiline aria-label="Your answer" contentEditable={!disabled} suppressContentEditableWarning spellCheck={false} autoCorrect="off" autoCapitalize="off"
        data-placeholder="Type your answer here" onPaste={onPaste} onDrop={(e) => e.preventDefault()}
        onInput={(e) => onChange((e.target as HTMLDivElement).innerHTML)}
        className="rich min-h-64 px-4 py-3 text-[1.0625rem] leading-relaxed outline-none" />
    </div>
  );
}
