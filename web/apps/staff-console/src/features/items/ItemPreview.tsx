import { Badge } from "@assess/ui";
import { cx, num } from "@assess/utils";
import { Check } from "lucide-react";
import { Html } from "../../lib/rich";

export interface PreviewOption { label?: string | null; body_html: string; is_correct: boolean; feedback?: string | null }
export interface RubricView {
  id: string; name: string; kind: string; max_marks: string;
  criteria: Array<{ id: string; criterion: string; weight: string; levels: Array<{ label: string; marks: number; descriptor?: string }> }>;
}

/** Fill-in-the-blank stems show [[n]] as a numbered gap. */
function stemWithBlanks(html: string): string {
  return html.replace(/\[\[(\d+)\]\]/g, '<span class="inline-block min-w-16 border-b-2 border-dashed border-current px-2 text-center font-semibold opacity-70">$1</span>');
}

/** An item as the candidate sees it, with the key and memo underneath for staff (A-03, A-12, paper preview). */
export function ItemPreview({
  itemType, stemHtml, options, keyData, explanation, rubric, marks, showKey = true, number,
}: {
  itemType: string; stemHtml: string; options: PreviewOption[]; keyData: Record<string, unknown> | null; explanation: string | null;
  rubric?: RubricView | null; marks?: string | number; showKey?: boolean; number?: number;
}) {
  const key = keyData ?? {};
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-start gap-3">
        {number !== undefined && <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-surface-muted text-sm font-semibold">{number}</span>}
        <Html className="min-w-0 flex-1 text-[15px]" html={itemType === "fill_blank" ? stemWithBlanks(stemHtml) : stemHtml} />
        {marks !== undefined && <span className="shrink-0 rounded-md bg-surface-muted px-2 py-0.5 text-sm tabular-nums text-muted">[{num(marks)}]</span>}
      </div>

      {options.length > 0 && (
        <ol className="flex flex-col gap-1.5">
          {options.map((o, i) => (
            <li key={i} className={cx("flex items-start gap-3 rounded-lg border px-3 py-2",
              showKey && o.is_correct && itemType !== "ordering" ? "border-success/50 bg-success-soft/50" : "border-border")}>
              <span className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-full bg-surface-muted text-xs font-semibold">{itemType === "ordering" ? i + 1 : o.label ?? "ABCDEFGHIJKL"[i]}</span>
              <Html className="min-w-0 flex-1" html={o.body_html} />
              {showKey && o.is_correct && itemType !== "ordering" && <Check aria-label="Correct" className="mt-0.5 size-5 text-success" />}
            </li>
          ))}
        </ol>
      )}

      {showKey && (
        <div className="flex flex-col gap-3 rounded-lg bg-surface-muted/70 p-4 text-sm">
          {itemType === "ordering" && <p className="text-muted">The order above is the correct order; candidates see it shuffled.</p>}
          {itemType === "matching" && Array.isArray(key.pairs) && (
            <table className="w-full text-left">
              <caption className="mb-1 text-left text-xs font-semibold uppercase tracking-wider text-subtle">Correct pairs</caption>
              <tbody>{(key.pairs as string[][]).map((p, i) => <tr key={i} className="border-t border-border first:border-0"><td className="py-1.5 pr-3 font-medium">{p[0]}</td><td className="py-1.5">→ {p[1]}</td></tr>)}</tbody>
            </table>
          )}
          {itemType === "numeric" && (
            <p><span className="font-semibold">Answer:</span> {String(key.value)}{Array.isArray(key.units) && key.units.length ? ` ${key.units[0]}` : ""}
              {Number(key.tolerance) > 0 && <span className="text-muted"> (± {String(key.tolerance)})</span>}</p>
          )}
          {itemType === "fill_blank" && Array.isArray(key.blanks) && (
            <ol className="flex flex-col gap-1">{(key.blanks as string[][]).map((b, i) => <li key={i}><span className="font-semibold">[{i + 1}]</span> {b.join(" / ")}</li>)}</ol>
          )}
          {itemType === "short" && (
            key.manual ? <p>Marked by a person.</p> : <p><span className="font-semibold">Accepted:</span> {((key.accepted as string[]) ?? []).join(" · ")}</p>
          )}
          {explanation && (
            <div><p className="mb-1 text-xs font-semibold uppercase tracking-wider text-subtle">{["long", "calculation", "upload"].includes(itemType) ? "Memo" : "Explanation"}</p><Html html={explanation} /></div>
          )}
          {rubric && <RubricTable rubric={rubric} />}
        </div>
      )}
    </div>
  );
}

export function RubricTable({ rubric }: { rubric: RubricView }) {
  return (
    <div>
      <p className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-subtle">Rubric <Badge tone="neutral">{rubric.name}</Badge></p>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[480px] border-collapse text-left text-sm">
          <tbody>
            {rubric.criteria.map((c) => (
              <tr key={c.id} className="border-t border-border align-top">
                <th scope="row" className="w-40 py-2 pr-3 font-medium">{c.criterion}</th>
                {c.levels.map((l, i) => (
                  <td key={i} className="py-2 pr-3"><span className="font-semibold tabular-nums">{l.marks}</span> <span className="text-muted">{l.label}</span></td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
