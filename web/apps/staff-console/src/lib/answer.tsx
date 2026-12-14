import { cx } from "@assess/utils";
import { Html } from "./rich";

type Opt = { label?: string | null; body_html: string; is_correct?: boolean };

/** A candidate's answer, shown the same way to markers, moderators and appeal reviewers. */
export function AnswerView({ itemType, answer, options = [], answerText }: {
  itemType: string; answer: Record<string, unknown> | null | undefined; options?: Opt[]; answerText?: string | null;
}) {
  if (!answer || Object.keys(answer).length === 0) return <p className="text-sm italic text-subtle">No answer given.</p>;
  if (Array.isArray(answer.selected)) {
    const sel = answer.selected as string[];
    return (
      <ul className="flex flex-col gap-1">
        {options.map((o, i) => {
          const label = o.label ?? "ABCDEFGHIJKL"[i]!;
          const chosen = sel.includes(label);
          return (
            <li key={label} className={cx("flex items-start gap-2 rounded-md px-2 py-1 text-sm",
              chosen && o.is_correct && "bg-success-soft", chosen && o.is_correct === false && "bg-danger-soft", !chosen && "text-muted")}>
              <span className={cx("grid size-5 shrink-0 place-items-center rounded-full text-[11px] font-semibold", chosen ? "bg-text text-canvas" : "bg-surface-muted")}>{label}</span>
              <Html html={o.body_html} className="min-w-0 flex-1" />
              {chosen && <span className="text-xs font-semibold">{o.is_correct ? "chosen ✓" : o.is_correct === false ? "chosen ✗" : "chosen"}</span>}
              {!chosen && o.is_correct && <span className="text-xs text-success">correct</span>}
            </li>
          );
        })}
      </ul>
    );
  }
  if (Array.isArray(answer.order)) {
    const byLabel = new Map(options.map((o, i) => [o.label ?? "ABCDEFGHIJKL"[i]!, o]));
    return <ol className="list-decimal pl-5 text-sm">{(answer.order as string[]).map((l) => <li key={l}><Html html={byLabel.get(l)?.body_html ?? l} /></li>)}</ol>;
  }
  if (Array.isArray(answer.pairs)) {
    return <ul className="text-sm">{(answer.pairs as string[][]).map((p, i) => <li key={i}>{p[0]} → <span className="font-medium">{p[1] ?? "—"}</span></li>)}</ul>;
  }
  if (Array.isArray(answer.blanks)) {
    return <ol className="flex flex-col gap-0.5 text-sm">{(answer.blanks as string[]).map((b, i) => <li key={i}><span className="text-subtle">[{i + 1}]</span> <span className="font-medium">{b || "—"}</span></li>)}</ol>;
  }
  if (answer.value !== undefined) return <p className="text-sm"><span className="font-mono text-base font-semibold">{String(answer.value)}</span>{answer.unit ? ` ${String(answer.unit)}` : ""}</p>;
  if (typeof answer.html === "string") return <Html html={answer.html} className="rounded-lg bg-surface-muted/60 p-3 text-[15px]" />;
  if (typeof answer.text === "string") return <p className="whitespace-pre-wrap text-[15px]">{answer.text}</p>;
  if (answer.file_id) return <p className="text-sm">Uploaded file {String(answer.file_name ?? "")}</p>;
  return <p className="whitespace-pre-wrap text-sm">{answerText ?? JSON.stringify(answer)}</p>;
}

/** Word count of an HTML answer, for long responses. */
export function wordCount(answer: Record<string, unknown> | null | undefined): number {
  const h = typeof answer?.html === "string" ? answer.html : typeof answer?.text === "string" ? answer.text : "";
  return h.replace(/<[^>]+>/g, " ").split(/\s+/).filter(Boolean).length;
}
