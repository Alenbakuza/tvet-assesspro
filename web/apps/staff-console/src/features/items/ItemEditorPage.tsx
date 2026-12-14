import { get, post, put, type Me } from "@assess/api-client";
import { Alert, Badge, Button, Card, Checkbox, Field, Input, PageHeader, Select, Skeleton, Textarea, useToast } from "@assess/ui";
import { cx } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowLeft, ArrowUp, Plus, Save, Trash2, TriangleAlert } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { auth } from "../../lib/auth";
import { fieldErrors, message, problems } from "../../lib/errors";
import { RichText } from "../../lib/rich";
import { TYPE_LABEL } from "./ItemsPage";
import type { ItemDetail } from "./ItemDetailPage";

interface Option { label?: string | null; body_html: string; is_correct: boolean; feedback?: string | null; fixed_position?: boolean }
interface Draft {
  subject_id: string; item_type: string; topic: string; outcome_code: string; cognitive_level: string; stem_html: string;
  marks: string; difficulty_est: string; time_est_sec: string; language: string; keywords: string[]; options: Option[];
  key: Record<string, unknown>; explanation: string; rubric_id: string;
}
interface Rubric { id: string; name: string; max_marks: string; subject_id: string | null; criteria: number }
interface Similar { id: string; topic: string; status: string; excerpt: string; score: number; warning: boolean }

const OPTION_TYPES = new Set(["mcq_single", "mcq_multi", "true_false", "ordering"]);
const MANUAL_TYPES = new Set(["long", "calculation", "upload"]);
const LEVELS = ["recall", "comprehension", "application", "analysis", "evaluation"];
const LETTERS = "ABCDEFGHIJKL";

function blank(subject: string): Draft {
  return {
    subject_id: subject, item_type: "mcq_single", topic: "", outcome_code: "", cognitive_level: "recall", stem_html: "", marks: "2",
    difficulty_est: "0.5", time_est_sec: "90", language: "en", keywords: [],
    options: [0, 1, 2, 3].map(() => ({ body_html: "", is_correct: false })), key: {}, explanation: "", rubric_id: "",
  };
}

/** Starting options and key when the author switches type, keeping whatever still makes sense. */
function retype(d: Draft, t: string): Draft {
  const next: Draft = { ...d, item_type: t, key: {} };
  if (t === "true_false") next.options = [{ body_html: "True", is_correct: true }, { body_html: "False", is_correct: false }];
  else if (OPTION_TYPES.has(t) && d.options.length < 3) next.options = [0, 1, 2, 3].map(() => ({ body_html: "", is_correct: false }));
  else if (!OPTION_TYPES.has(t)) next.options = [];
  if (t === "matching") next.key = { pairs: [["", ""], ["", ""], ["", ""]] };
  if (t === "numeric") next.key = { value: "", tolerance: "0", units: [] };
  if (t === "fill_blank") next.key = { blanks: [[""]], case_sensitive: false };
  if (t === "short") next.key = { accepted: [""], manual: false };
  return next;
}

function fromDetail(it: ItemDetail): Draft {
  const c = it.current;
  return {
    subject_id: it.subject_id, item_type: it.item_type, topic: it.topic, outcome_code: it.outcome_code ?? "", cognitive_level: it.cognitive_level,
    stem_html: c.stem_html, marks: String(Number(c.marks)), difficulty_est: c.difficulty_est ?? "", time_est_sec: c.time_est_sec ? String(c.time_est_sec) : "",
    language: c.language, keywords: c.keywords ?? [], options: c.options.map((o) => ({ ...o })), key: (c.key ?? {}) as Record<string, unknown>,
    explanation: c.explanation ?? "", rubric_id: c.rubric_id ?? "",
  };
}

/** A-02: write or edit an item. Type-specific answer keys, metadata the API needs for approval, and a similarity check. */
export function ItemEditorPage() {
  const { id } = useParams();
  const me = auth((s) => s.me) as Me;
  const existing = useQuery({ queryKey: ["items", id], queryFn: () => get<ItemDetail>(`/items/${id}`), enabled: !!id });
  if (id && existing.isPending) return <Skeleton className="h-96" />;
  if (id && existing.isError) return <Alert tone="danger" title="This item could not be opened">{message(existing.error)}</Alert>;
  return <Editor key={id ?? "new"} me={me} item={existing.data} />;
}

function Editor({ me, item }: { me: Me; item: ItemDetail | undefined }) {
  const nav = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const [d, setD] = useState<Draft>(() => (item ? fromDetail(item) : blank(me.subjects[0]?.id ?? "")));
  const [kw, setKw] = useState("");
  const [similar, setSimilar] = useState<Similar[]>([]);
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((p) => ({ ...p, [k]: v }));
  const facets = useQuery({
    queryKey: ["items", "facets", d.subject_id],
    queryFn: () => get<{ topics: Array<{ value: string }>; outcomes: Array<{ value: string }> }>("/items/facets", { subject_id: d.subject_id }),
    enabled: !!d.subject_id,
  });
  const rubrics = useQuery({ queryKey: ["rubrics"], queryFn: () => get<Rubric[]>("/rubrics"), enabled: MANUAL_TYPES.has(d.item_type) || d.item_type === "short" });

  // Similarity check while writing (FR-AP-QB-07): a debounced look-up once the stem has some substance.
  useEffect(() => {
    const text = d.stem_html.replace(/<[^>]+>/g, " ").trim();
    if (text.length < 25 || !d.subject_id) { setSimilar([]); return; }
    const t = setTimeout(() => {
      post<{ items: Similar[] }>("/items/similar", { subject_id: d.subject_id, stem_html: d.stem_html, exclude_id: item?.id })
        .then((r) => setSimilar(r.items.filter((s) => s.warning))).catch(() => setSimilar([]));
    }, 900);
    return () => clearTimeout(t);
  }, [d.stem_html, d.subject_id, item?.id]);

  const body = () => ({
    subject_id: d.subject_id, item_type: d.item_type, topic: d.topic.trim(), outcome_code: d.outcome_code || null,
    cognitive_level: d.cognitive_level, stem_html: d.stem_html, marks: d.marks, difficulty_est: d.difficulty_est === "" ? null : d.difficulty_est,
    time_est_sec: d.time_est_sec ? Number(d.time_est_sec) : null, language: d.language, keywords: d.keywords,
    options: OPTION_TYPES.has(d.item_type) ? d.options.map((o, i) => ({ ...o, label: LETTERS[i] })) : [],
    key: cleanKey(d), explanation: d.explanation || null, rubric_id: d.rubric_id || null,
  });
  const save = useMutation({
    mutationFn: async (then: "stay" | "submit") => {
      const saved = item
        ? await put<{ id?: string }>(`/items/${item.id}`, body(), { ifMatch: item.row_version })
        : await post<{ id: string }>("/items", body());
      const itemId = item?.id ?? saved.id!;
      if (then === "submit") await post(`/items/${itemId}/submit`);
      return { itemId, then };
    },
    onSuccess: ({ itemId, then }) => {
      void qc.invalidateQueries({ queryKey: ["items"] });
      toast(then === "submit" ? "Saved and sent for review" : item ? "Saved as a new draft version" : "Item saved as a draft");
      nav(`/items/${itemId}`);
    },
  });
  const errs = fieldErrors(save.error);
  const err = (f: string) => errs[f];
  const outcomes = facets.data?.outcomes.map((o) => o.value) ?? [];
  const topics = facets.data?.topics.map((t) => t.value) ?? [];
  const isOption = OPTION_TYPES.has(d.item_type);
  const subjectRubrics = (rubrics.data ?? []).filter((r) => !r.subject_id || r.subject_id === d.subject_id);
  const listed = problems(save.error);

  return (
    <form className="flex flex-col gap-5" onSubmit={(e) => { e.preventDefault(); save.mutate("stay"); }} noValidate>
      <PageHeader
        title={item ? `Edit item · v${item.current.version}` : "New item"}
        subtitle={item && ["approved", "in_use"].includes(item.status)
          ? "This item is approved. Saving creates a new version that goes back through review; papers keep the version they used."
          : "Items start as drafts. Submit for review when the key and metadata are complete."}
        back={<Link to={item ? `/items/${item.id}` : "/items"} className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />{item ? "Back to item" : "Item bank"}</Link>}
        actions={<>
          <Button type="submit" variant="secondary" loading={save.isPending && save.variables === "stay"} icon={<Save aria-hidden className="size-4" />}>Save draft</Button>
          <Button type="button" loading={save.isPending && save.variables === "submit"} onClick={() => save.mutate("submit")}>Save and submit</Button>
        </>}
      />
      {save.isError && (
        <Alert tone="danger" title="The item was not saved">
          {message(save.error)}
          {listed.length > 1 && <ul className="mt-1 list-disc pl-5">{listed.map((p) => <li key={p}>{p}</li>)}</ul>}
        </Alert>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex flex-col gap-5">
          <Card className="flex flex-col gap-4 p-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Subject" required error={err("subject_id")}>
                {(f) => (
                  <Select {...f} value={d.subject_id} disabled={!!item} onChange={(e) => set("subject_id", e.target.value)}>
                    {me.subjects.map((s) => <option key={s.id} value={s.id}>{s.code} · {s.name}</option>)}
                  </Select>
                )}
              </Field>
              <Field label="Item type" required error={err("item_type")}>
                {(f) => (
                  <Select {...f} value={d.item_type} onChange={(e) => setD((p) => retype(p, e.target.value))}>
                    {Object.entries(TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </Select>
                )}
              </Field>
            </div>
            <Field label="Question" required error={err("stem_html")}
              hint={d.item_type === "fill_blank" ? "Mark each blank as [[1]], [[2]] and so on, in order." : "Write the question as the candidate will see it."}>
              {(f) => <RichText id={f.id} label="Question" value={d.stem_html} onChange={(v) => set("stem_html", v)} minRows={5}
                invalid={!!f["aria-invalid"]} describedBy={f["aria-describedby"]} placeholder="Type the question…" />}
            </Field>
            {similar.length > 0 && (
              <Alert tone="warning" title="Similar items already exist">
                <ul className="mt-1 flex flex-col gap-1">
                  {similar.map((s) => (
                    <li key={s.id}><Link className="font-medium underline" to={`/items/${s.id}`} target="_blank">{s.topic}</Link>: “{s.excerpt.slice(0, 90)}” ({Math.round(s.score * 100)}% alike)</li>
                  ))}
                </ul>
              </Alert>
            )}
          </Card>

          <Card className="flex flex-col gap-4 p-5">
            <div>
              <h2 className="text-base font-semibold">{isOption ? (d.item_type === "ordering" ? "Items in the correct order" : "Options") : MANUAL_TYPES.has(d.item_type) ? "Memorandum" : "Answer key"}</h2>
              <p className="text-sm text-muted">{KEY_HINT[d.item_type]}</p>
            </div>
            {isOption && <OptionsEditor d={d} setD={setD} error={err("options")} />}
            {d.item_type === "matching" && <PairsEditor d={d} setD={setD} error={err("key.pairs")} />}
            {d.item_type === "numeric" && <NumericEditor d={d} setD={setD} error={err("key.value")} />}
            {d.item_type === "fill_blank" && <BlanksEditor d={d} setD={setD} error={err("key.blanks")} />}
            {d.item_type === "short" && <ShortEditor d={d} setD={setD} error={err("key.accepted")} />}
            {(MANUAL_TYPES.has(d.item_type) || d.item_type === "short") && (
              <Field label="Rubric" hint="Markers see the rubric beside each script. Leave empty to mark from the memo alone." error={err("rubric_id")}>
                {(f) => (
                  <Select {...f} value={d.rubric_id} onChange={(e) => set("rubric_id", e.target.value)}>
                    <option value="">No rubric</option>
                    {subjectRubrics.map((r) => <option key={r.id} value={r.id}>{r.name} · {Number(r.max_marks)} marks</option>)}
                  </Select>
                )}
              </Field>
            )}
            <Field label={MANUAL_TYPES.has(d.item_type) ? "Memo for markers" : "Explanation"} error={err("explanation")}
              hint={MANUAL_TYPES.has(d.item_type) ? "The model answer and where marks are earned. Required unless you link a rubric." : "Shown to candidates in practice mode and after results are released."}>
              {(f) => <RichText id={f.id} label="Memo" value={d.explanation} onChange={(v) => set("explanation", v)} minRows={MANUAL_TYPES.has(d.item_type) ? 6 : 3}
                invalid={!!f["aria-invalid"]} describedBy={f["aria-describedby"]} />}
            </Field>
          </Card>
        </div>

        <aside className="flex flex-col gap-5">
          <Card className="flex flex-col gap-4 p-5">
            <h2 className="text-base font-semibold">Metadata</h2>
            <Field label="Topic" required error={err("topic")}>
              {(f) => <>
                <Input {...f} list="topics" value={d.topic} onChange={(e) => set("topic", e.target.value)} maxLength={120} />
                <datalist id="topics">{topics.map((t) => <option key={t} value={t} />)}</datalist>
              </>}
            </Field>
            <Field label="Learning outcome" required error={err("outcome_code")}>
              {(f) => <>
                <Input {...f} list="outcomes" value={d.outcome_code} onChange={(e) => set("outcome_code", e.target.value.toUpperCase())} maxLength={40} placeholder="e.g. MATH-N4-LO2" />
                <datalist id="outcomes">{outcomes.map((t) => <option key={t} value={t} />)}</datalist>
              </>}
            </Field>
            <Field label="Cognitive level" required error={err("cognitive_level")}>
              {(f) => (
                <Select {...f} value={d.cognitive_level} onChange={(e) => set("cognitive_level", e.target.value)}>
                  {LEVELS.map((l) => <option key={l} value={l}>{l[0]!.toUpperCase() + l.slice(1)}</option>)}
                </Select>
              )}
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Marks" required error={err("marks")}>
                {(f) => <Input {...f} inputMode="decimal" value={d.marks} onChange={(e) => set("marks", e.target.value)} />}
              </Field>
              <Field label="Time (seconds)" required error={err("time_est_sec")}>
                {(f) => <Input {...f} inputMode="numeric" value={d.time_est_sec} onChange={(e) => set("time_est_sec", e.target.value.replace(/\D/g, ""))} />}
              </Field>
            </div>
            <Field label="Expected difficulty" required error={err("difficulty_est")} hint="Share of candidates you expect to get it right.">
              {(f) => (
                <div className="flex items-center gap-3">
                  <input {...f} type="range" min={0.05} max={0.95} step={0.05} value={d.difficulty_est || "0.5"} onChange={(e) => set("difficulty_est", e.target.value)} className="flex-1 accent-[var(--color-primary)]" />
                  <span className="w-12 text-right tabular-nums text-sm">{Math.round(Number(d.difficulty_est || 0.5) * 100)}%</span>
                </div>
              )}
            </Field>
            <Field label="Keywords" required error={err("keywords")} hint="Press Enter after each keyword.">
              {(f) => (
                <div className="flex flex-col gap-2">
                  {d.keywords.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {d.keywords.map((k) => (
                        <button key={k} type="button" onClick={() => set("keywords", d.keywords.filter((x) => x !== k))}
                          className="inline-flex min-h-8 items-center gap-1 rounded-full bg-primary-soft px-2.5 text-sm text-primary" aria-label={`Remove ${k}`}>
                          {k}<span aria-hidden>×</span>
                        </button>
                      ))}
                    </div>
                  )}
                  <Input {...f} value={kw} onChange={(e) => setKw(e.target.value)} placeholder="Add a keyword"
                    onKeyDown={(e) => {
                      if ((e.key === "Enter" || e.key === ",") && kw.trim()) {
                        e.preventDefault();
                        if (!d.keywords.includes(kw.trim()) && d.keywords.length < 20) set("keywords", [...d.keywords, kw.trim()]);
                        setKw("");
                      }
                    }} />
                </div>
              )}
            </Field>
            <Field label="Language" error={err("language")}>
              {(f) => (
                <Select {...f} value={d.language} onChange={(e) => set("language", e.target.value)}>
                  <option value="en">English</option><option value="zu">isiZulu</option><option value="af">Afrikaans</option>
                  <option value="xh">isiXhosa</option><option value="st">Sesotho</option>
                </Select>
              )}
            </Field>
          </Card>
          <Checklist d={d} />
        </aside>
      </div>
    </form>
  );
}

const KEY_HINT: Record<string, string> = {
  mcq_single: "Mark exactly one option as correct. Options are shuffled for each candidate unless fixed.",
  mcq_multi: "Mark every correct option. Candidates must choose all of them for full marks.",
  true_false: "Mark the correct statement.",
  ordering: "List the items in the correct order. Candidates see them shuffled.",
  matching: "Each row is a pair. Candidates match the left column to the right.",
  numeric: "The correct value and how far off an answer may be and still earn the marks.",
  fill_blank: "Accepted answers for each blank, in the order the blanks appear.",
  short: "Answers the system accepts automatically. Anything else goes to a marker.",
  long: "Marked by a person. Give markers a memo or a rubric.",
  calculation: "Marked by a person, with method marks. Give markers a memo or a rubric.",
  upload: "Candidates upload a file. Give markers a memo or a rubric.",
};

function cleanKey(d: Draft): Record<string, unknown> | null {
  const k = d.key;
  switch (d.item_type) {
    case "matching": return { pairs: ((k.pairs as string[][]) ?? []).filter((p) => p[0]?.trim() || p[1]?.trim()) };
    case "numeric": return { value: k.value, tolerance: k.tolerance || "0", units: ((k.units as string[]) ?? []).filter(Boolean) };
    case "fill_blank": return { blanks: ((k.blanks as string[][]) ?? []).map((b) => b.map((x) => x.trim()).filter(Boolean)), case_sensitive: !!k.case_sensitive };
    case "short": return { accepted: ((k.accepted as string[]) ?? []).map((x) => x.trim()).filter(Boolean), manual: !!k.manual };
    case "mcq_single": case "mcq_multi": case "ordering": return { shuffle_options: k.shuffle_options !== false };
    default: return null;
  }
}

type EditorProps = { d: Draft; setD: React.Dispatch<React.SetStateAction<Draft>>; error?: string };

function Err({ children }: { children?: ReactNode }) {
  return children ? <p role="alert" className="text-sm font-medium text-danger">{children}</p> : null;
}

function OptionsEditor({ d, setD, error }: EditorProps) {
  const single = d.item_type === "mcq_single" || d.item_type === "true_false";
  const ordering = d.item_type === "ordering";
  const upd = (i: number, o: Partial<Option>) => setD((p) => ({ ...p, options: p.options.map((x, j) => (j === i ? { ...x, ...o } : single && o.is_correct ? { ...x, is_correct: false } : x)) }));
  const move = (i: number, by: number) => setD((p) => {
    const o = [...p.options]; const [x] = o.splice(i, 1); o.splice(i + by, 0, x!); return { ...p, options: o };
  });
  return (
    <div className="flex flex-col gap-2">
      <ol className="flex flex-col gap-2">
        {d.options.map((o, i) => (
          <li key={i} className={cx("flex items-start gap-3 rounded-lg border p-3", o.is_correct && !ordering ? "border-success/50 bg-success-soft/40" : "border-border")}>
            <span className="mt-2 grid size-7 shrink-0 place-items-center rounded-full bg-surface-muted text-sm font-semibold">{ordering ? i + 1 : LETTERS[i]}</span>
            <div className="min-w-0 flex-1">
              {d.item_type === "true_false"
                ? <p className="py-2">{o.body_html}</p>
                : <RichText compact label={`Option ${LETTERS[i]}`} value={o.body_html} onChange={(v) => upd(i, { body_html: v })} minRows={1} />}
            </div>
            <div className="flex shrink-0 items-center gap-1 pt-1">
              {ordering ? <>
                <Button type="button" size="sm" variant="ghost" aria-label="Move up" disabled={i === 0} onClick={() => move(i, -1)}><ArrowUp className="size-4" /></Button>
                <Button type="button" size="sm" variant="ghost" aria-label="Move down" disabled={i === d.options.length - 1} onClick={() => move(i, 1)}><ArrowDown className="size-4" /></Button>
              </> : (
                <label className="flex min-h-10 cursor-pointer items-center gap-2 rounded-md px-2 text-sm hover:bg-surface-muted">
                  <input type={single ? "radio" : "checkbox"} name="correct" checked={o.is_correct} onChange={(e) => upd(i, { is_correct: e.target.checked })} className="size-4 accent-[var(--color-success)]" />
                  Correct
                </label>
              )}
              {d.item_type !== "true_false" && d.options.length > 2 && (
                <Button type="button" size="sm" variant="ghost" aria-label={`Remove option ${LETTERS[i]}`} onClick={() => setD((p) => ({ ...p, options: p.options.filter((_, j) => j !== i) }))}><Trash2 className="size-4" /></Button>
              )}
            </div>
          </li>
        ))}
      </ol>
      <Err>{error}</Err>
      {d.item_type !== "true_false" && d.options.length < 12 && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Button type="button" size="sm" variant="secondary" icon={<Plus aria-hidden className="size-4" />} onClick={() => setD((p) => ({ ...p, options: [...p.options, { body_html: "", is_correct: false }] }))}>Add {ordering ? "item" : "option"}</Button>
          {!ordering && <Checkbox label="Shuffle options for each candidate" checked={d.key.shuffle_options !== false} onChange={(e) => setD((p) => ({ ...p, key: { ...p.key, shuffle_options: e.target.checked } }))} />}
        </div>
      )}
    </div>
  );
}

function PairsEditor({ d, setD, error }: EditorProps) {
  const pairs = (d.key.pairs as string[][]) ?? [];
  const upd = (next: string[][]) => setD((p) => ({ ...p, key: { ...p.key, pairs: next } }));
  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-[1fr_1fr_auto] gap-2 text-xs font-semibold uppercase tracking-wider text-subtle"><span>Left</span><span>Matches</span><span className="w-9" /></div>
      {pairs.map((pr, i) => (
        <div key={i} className="grid grid-cols-[1fr_1fr_auto] gap-2">
          <Input aria-label={`Pair ${i + 1} left`} value={pr[0] ?? ""} onChange={(e) => upd(pairs.map((x, j) => (j === i ? [e.target.value, x[1] ?? ""] : x)))} />
          <Input aria-label={`Pair ${i + 1} right`} value={pr[1] ?? ""} onChange={(e) => upd(pairs.map((x, j) => (j === i ? [x[0] ?? "", e.target.value] : x)))} />
          <Button type="button" size="sm" variant="ghost" aria-label={`Remove pair ${i + 1}`} disabled={pairs.length <= 2} onClick={() => upd(pairs.filter((_, j) => j !== i))}><Trash2 className="size-4" /></Button>
        </div>
      ))}
      <Err>{error}</Err>
      <div><Button type="button" size="sm" variant="secondary" icon={<Plus aria-hidden className="size-4" />} onClick={() => upd([...pairs, ["", ""]])}>Add pair</Button></div>
    </div>
  );
}

function NumericEditor({ d, setD, error }: EditorProps) {
  const k = d.key as { value?: string; tolerance?: string; units?: string[] };
  const upd = (o: Partial<typeof k>) => setD((p) => ({ ...p, key: { ...p.key, ...o } }));
  return (
    <div className="flex flex-col gap-2">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Correct value" required>{(f) => <Input {...f} inputMode="decimal" value={String(k.value ?? "")} onChange={(e) => upd({ value: e.target.value })} />}</Field>
        <Field label="Tolerance (±)">{(f) => <Input {...f} inputMode="decimal" value={String(k.tolerance ?? "0")} onChange={(e) => upd({ tolerance: e.target.value })} />}</Field>
        <Field label="Unit" hint="Optional">{(f) => <Input {...f} value={k.units?.[0] ?? ""} onChange={(e) => upd({ units: e.target.value ? [e.target.value] : [] })} placeholder="e.g. kJ" />}</Field>
      </div>
      <Err>{error}</Err>
    </div>
  );
}

function BlanksEditor({ d, setD, error }: EditorProps) {
  const blanks = (d.key.blanks as string[][]) ?? [];
  const inStem = (d.stem_html.match(/\[\[\d+\]\]/g) ?? []).length;
  const upd = (next: string[][]) => setD((p) => ({ ...p, key: { ...p.key, blanks: next } }));
  return (
    <div className="flex flex-col gap-3">
      {inStem !== blanks.length && inStem > 0 && (
        <Alert tone="warning">The question has {inStem} blank{inStem === 1 ? "" : "s"} but the key has {blanks.length}.{" "}
          <button type="button" className="font-medium underline" onClick={() => upd(Array.from({ length: inStem }, (_, i) => blanks[i] ?? [""]))}>Match the key to the question</button>
        </Alert>
      )}
      {blanks.map((b, i) => (
        <Field key={i} label={`Blank [[${i + 1}]]`} hint="Separate alternative answers with a comma.">
          {(f) => <Input {...f} value={b.join(", ")} onChange={(e) => upd(blanks.map((x, j) => (j === i ? e.target.value.split(",").map((s) => s.trimStart()) : x)))} />}
        </Field>
      ))}
      <Err>{error}</Err>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button type="button" size="sm" variant="secondary" icon={<Plus aria-hidden className="size-4" />} onClick={() => upd([...blanks, [""]])}>Add blank</Button>
        <Checkbox label="Answers are case-sensitive" checked={!!d.key.case_sensitive} onChange={(e) => setD((p) => ({ ...p, key: { ...p.key, case_sensitive: e.target.checked } }))} />
      </div>
    </div>
  );
}

function ShortEditor({ d, setD, error }: EditorProps) {
  const accepted = (d.key.accepted as string[]) ?? [];
  return (
    <div className="flex flex-col gap-3">
      <Field label="Accepted answers" hint="One per line. Matching ignores case and extra spaces.">
        {(f) => <Textarea {...f} rows={4} disabled={!!d.key.manual} value={accepted.join("\n")}
          onChange={(e) => setD((p) => ({ ...p, key: { ...p.key, accepted: e.target.value.split("\n") } }))} />}
      </Field>
      <Err>{error}</Err>
      <Checkbox label="Always send to a marker instead" checked={!!d.key.manual} onChange={(e) => setD((p) => ({ ...p, key: { ...p.key, manual: e.target.checked } }))} />
    </div>
  );
}

/** What still blocks submission, mirroring the server's checks so authors see them before saving. */
function Checklist({ d }: { d: Draft }) {
  const checks = useMemo(() => {
    const text = d.stem_html.replace(/<[^>]+>/g, "").trim();
    const correct = d.options.filter((o) => o.is_correct).length;
    const keyOk = (() => {
      switch (d.item_type) {
        case "mcq_single": case "true_false": return correct === 1 && d.options.every((o) => o.body_html.replace(/<[^>]+>/g, "").trim());
        case "mcq_multi": return correct >= 1 && d.options.length >= 3;
        case "ordering": return d.options.length >= 3;
        case "matching": return ((d.key.pairs as string[][]) ?? []).filter((p) => p[0]?.trim() && p[1]?.trim()).length >= 2;
        case "numeric": return String(d.key.value ?? "").trim() !== "" && !Number.isNaN(Number(d.key.value));
        case "fill_blank": return ((d.key.blanks as string[][]) ?? []).length > 0 && ((d.key.blanks as string[][]) ?? []).every((b) => b.some((x) => x.trim()));
        case "short": return !!d.key.manual || ((d.key.accepted as string[]) ?? []).some((x) => x.trim());
        default: return !!d.explanation.replace(/<[^>]+>/g, "").trim() || !!d.rubric_id;
      }
    })();
    return [
      ["Question written", !!text],
      ["Answer key or memo complete", keyOk],
      ["Topic and outcome", !!d.topic.trim() && !!d.outcome_code],
      ["Marks, time and difficulty", Number(d.marks) > 0 && !!d.time_est_sec && d.difficulty_est !== ""],
      ["At least one keyword", d.keywords.length > 0],
      ["Images have alt text", !/<img(?![^>]*\balt=)[^>]*>/i.test(d.stem_html)],
    ] as Array<[string, boolean]>;
  }, [d]);
  const done = checks.filter((c) => c[1]).length;
  return (
    <Card className="p-5">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-base font-semibold">Ready for review</h2>
        <Badge tone={done === checks.length ? "success" : "warning"}>{done} of {checks.length}</Badge>
      </div>
      <ul className="flex flex-col gap-2 text-sm">
        {checks.map(([label, ok]) => (
          <li key={label} className="flex items-center gap-2">
            {ok ? <span aria-hidden className="grid size-5 place-items-center rounded-full bg-success text-[11px] font-bold text-white">✓</span>
              : <TriangleAlert aria-hidden className="size-5 text-warning" />}
            <span className={ok ? "text-muted" : ""}>{label}</span>
            <span className="sr-only">{ok ? "done" : "not done"}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
