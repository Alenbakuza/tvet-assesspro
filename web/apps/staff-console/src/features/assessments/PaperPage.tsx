import { download, get, post, put } from "@assess/api-client";
import { Alert, Badge, Button, Card, Checkbox, Dialog, EmptyState, Field, Input, PageHeader, SectionCard, Select, Textarea, Timeline, useToast } from "@assess/ui";
import { cx, formatDate, formatDateTime, human, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown, ArrowLeft, ArrowUp, CheckCircle2, Download, FilePlus2, GitBranch, Lock, LockOpen, Pencil, Save, Search, Send, ShieldCheck, Trash2, Undo2,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { message } from "../../lib/errors";
import { useStaff } from "../../lib/refs";
import { QueryView, Status } from "../../lib/ui";
import { ItemPreview, type PreviewOption } from "../items/ItemPreview";
import { TYPE_LABEL, type ItemRow } from "../items/ItemsPage";
import type { ItemDetail } from "../items/ItemDetailPage";

interface PaperItem {
  id: string; position: number; section: string | null; marks: string; locked: boolean; shuffle_group: string | null; version_id: string; version: number;
  stem_html: string; item_type: string; topic: string; outcome_code: string | null; cognitive_level: string; item_status: string;
  options: PreviewOption[]; key: Record<string, unknown> | null; explanation: string | null; rubric_id: string | null; auto_markable: boolean;
  set_title: string | null; set_stimulus: string | null;
}
interface CoverageRow { dimension: string; value: string; target: number; actual: number; status: string }
interface Paper {
  id: string; title: string; form_code: string; status: string; row_version: number; tolerance_reason: string | null;
  assessment: { id: string; name: string; total_marks: string; duration_min: number | null; subject_id: string; exam_on: string | null };
  version: null | { id: string; version: number; content_hash: string; memo_complete: boolean; instructions_html: string | null; permitted_tools: string[];
    coverage: { rows: CoverageRow[]; within_tolerance: boolean } | null; exceptions: unknown[]; approved_at: string | null };
  items: PaperItem[];
  versions: Array<{ id: string; version: number; created_at: string; approved_at: string | null; superseded_at: string | null; content_hash: string; created_by_name: string | null }>;
  approvals: Array<{ id: string; stage: string; decision: string; decided_at: string; comment: string | null; decided_by_name: string; version: number }>;
  reviews: Array<{ id: string; status: string; decision: string | null; is_external: boolean; summary: string | null; completed_at: string | null; due_on: string | null; moderator_name: string; version: number }>;
  sessions: Array<{ id: string; name: string; starts_at: string; status: string }>;
  can: { view_content: boolean; edit: boolean; submit: boolean; moderate: boolean; hod_approve: boolean; release: boolean; export: boolean; break_glass: boolean };
}
type Row = { question_version_id: string; marks: string; section: string | null; locked: boolean; shuffle_group: string | null; preview: PaperItem };

/** A-09 paper builder and A-10 approval: the paper as candidates will see it, its coverage, and its sign-off trail. */
export function PaperPage() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["papers", id], queryFn: () => get<Paper>(`/papers/${id}`) });
  return <QueryView query={q}>{(p) => <View p={p} />}</QueryView>;
}

function View({ p }: { p: Paper }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [editing, setEditing] = useState<Row[] | null>(null);
  const [dialog, setDialog] = useState<null | "submit" | "hod" | "version" | "add">(null);
  const [showKeys, setShowKeys] = useState(true);
  const refresh = () => { void qc.invalidateQueries({ queryKey: ["papers", p.id] }); void qc.invalidateQueries({ queryKey: ["assessments"] }); };
  const save = useMutation({
    mutationFn: (rows: Row[]) => put(`/papers/${p.id}/items`, { items: rows.map(({ preview: _, ...r }) => r) }, { ifMatch: p.row_version }),
    onSuccess: () => { refresh(); setEditing(null); toast("Paper saved"); },
  });
  const rows: Row[] = editing ?? p.items.map((i) => ({ question_version_id: i.version_id, marks: i.marks, section: i.section, locked: i.locked, shuffle_group: i.shuffle_group, preview: i }));
  const total = rows.reduce((s, r) => s + Number(r.marks), 0);
  const target = Number(p.assessment.total_marks);
  const sections = useMemo(() => {
    const out: Array<{ name: string; rows: Array<Row & { index: number }> }> = [];
    rows.forEach((r, index) => {
      const name = r.section ?? "Questions";
      const last = out[out.length - 1];
      if (last && last.name === name) last.rows.push({ ...r, index }); else out.push({ name, rows: [{ ...r, index }] });
    });
    return out;
  }, [rows]);
  const move = (i: number, by: number) => { const n = [...rows]; const [x] = n.splice(i, 1); n.splice(i + by, 0, x!); setEditing(n); };
  const cov = p.version?.coverage;
  const pending = p.reviews.filter((r) => r.status !== "completed" && r.version === p.version?.version);

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        back={<Link to={`/assessments/${p.assessment.id}`} className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />{p.assessment.name}</Link>}
        title={<span className="flex flex-wrap items-center gap-2">Form {p.form_code}<Status value={p.status} />{p.version && <Badge>v{p.version.version}</Badge>}</span>}
        subtitle={`${p.items.length} questions · ${num(total, 0)} of ${num(target, 0)} marks${p.assessment.duration_min ? ` · ${p.assessment.duration_min} minutes` : ""}${p.assessment.exam_on ? ` · written ${formatDate(p.assessment.exam_on)}` : ""}`}
        actions={editing ? <>
          <Button variant="secondary" onClick={() => setEditing(null)}>Discard</Button>
          <Button variant="secondary" icon={<FilePlus2 aria-hidden className="size-4" />} onClick={() => setDialog("add")}>Add items</Button>
          <Button icon={<Save aria-hidden className="size-4" />} loading={save.isPending} onClick={() => save.mutate(editing)}>Save paper</Button>
        </> : <>
          {p.can.export && <ExportMenu paperId={p.id} title={p.title} />}
          {p.can.edit && p.status === "draft" && <Button variant="secondary" icon={<Pencil aria-hidden className="size-4" />} onClick={() => setEditing(rows)}>Edit</Button>}
          {p.can.edit && p.status === "approved" && <Button variant="secondary" icon={<GitBranch aria-hidden className="size-4" />} onClick={() => setDialog("version")}>New version</Button>}
          {p.can.submit && p.status === "draft" && <Button icon={<Send aria-hidden className="size-4" />} onClick={() => setDialog("submit")}>Submit for moderation</Button>}
          {p.can.hod_approve && p.status === "awaiting_hod" && <Button icon={<ShieldCheck aria-hidden className="size-4" />} onClick={() => setDialog("hod")}>Approve paper</Button>}
        </>}
      />
      {save.isError && <Alert tone="danger" title="The paper was not saved">{message(save.error)}</Alert>}
      {p.status === "in_moderation" && pending.length > 0 && (
        <Alert tone="info" title="With the moderators">{pending.map((r) => `${r.moderator_name}${r.is_external ? " (external)" : ""}${r.due_on ? `, due ${formatDate(r.due_on)}` : ""}`).join("; ")}. The content is frozen until they finish.</Alert>
      )}
      {p.status === "awaiting_hod" && <Alert tone="info" title="Moderators approved this version">The head of department signs off this exact version. Any change after approval needs a new version.</Alert>}
      {editing && Math.abs(total - target) > 0.001 && <Alert tone="warning">The paper totals {num(total)} marks; the assessment is out of {num(target)}.</Alert>}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex flex-col gap-5">
          {!p.can.view_content ? (
            <Alert tone="info" title="Paper content is restricted">You can see the structure but not the questions. Content is visible to the author, moderators, the head of department and, after release, the exam office.</Alert>
          ) : rows.length === 0 ? (
            <Card className="p-5"><EmptyState title="This paper has no questions" action={p.can.edit ? <Button size="sm" onClick={() => { setEditing([]); setDialog("add"); }}>Add items from the bank</Button> : undefined}>Assemble from the blueprint on the assessment page, or add items by hand.</EmptyState></Card>
          ) : (
            <>
              {p.version?.instructions_html && !editing && (
                <Card className="p-5"><p className="mb-2 text-xs font-semibold uppercase tracking-wider text-subtle">Instructions to candidates</p><div className="rich text-[15px]" dangerouslySetInnerHTML={{ __html: p.version.instructions_html }} /></Card>
              )}
              <div className="flex items-center justify-end"><Checkbox label="Show answer keys and memos" checked={showKeys} onChange={(e) => setShowKeys(e.target.checked)} /></div>
              {sections.map((s) => (
                <section key={s.name} aria-label={s.name} className="flex flex-col gap-3">
                  <h2 className="flex items-center gap-3 text-sm font-semibold uppercase tracking-wider text-subtle">{s.name}<span className="h-px flex-1 bg-border" /><span className="tabular-nums">{num(s.rows.reduce((a, r) => a + Number(r.marks), 0), 0)} marks</span></h2>
                  {s.rows.map((r) => (
                    <Card key={r.question_version_id} className={cx("p-5", editing && r.locked && "ring-2 ring-primary/30")}>
                      <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-muted">
                        <Badge>{TYPE_LABEL[r.preview.item_type]}</Badge>
                        <span>{r.preview.topic}</span><span>·</span><span>{r.preview.outcome_code}</span><span>·</span><span>{human(r.preview.cognitive_level)}</span>
                        {!r.preview.auto_markable && <Badge tone="info">Marked by a person</Badge>}
                        {editing && (
                          <span className="ml-auto flex items-center gap-1">
                            <label className="flex items-center gap-1">Marks<Input aria-label="Marks" className="h-8 w-16 text-sm" inputMode="decimal" value={r.marks} onChange={(e) => setEditing(rows.map((x, j) => (j === r.index ? { ...x, marks: e.target.value } : x)))} /></label>
                            <Button size="sm" variant="ghost" aria-label={r.locked ? "Unlock" : "Lock so reassembly keeps it"} aria-pressed={r.locked} onClick={() => setEditing(rows.map((x, j) => (j === r.index ? { ...x, locked: !x.locked } : x)))}>{r.locked ? <Lock className="size-4 text-primary" /> : <LockOpen className="size-4" />}</Button>
                            <Button size="sm" variant="ghost" aria-label="Move up" disabled={r.index === 0} onClick={() => move(r.index, -1)}><ArrowUp className="size-4" /></Button>
                            <Button size="sm" variant="ghost" aria-label="Move down" disabled={r.index === rows.length - 1} onClick={() => move(r.index, 1)}><ArrowDown className="size-4" /></Button>
                            <Button size="sm" variant="ghost" aria-label="Remove from paper" onClick={() => setEditing(rows.filter((_, j) => j !== r.index))}><Trash2 className="size-4" /></Button>
                          </span>
                        )}
                      </div>
                      {r.preview.set_stimulus && <div className="rich mb-3 rounded-lg border-l-4 border-primary/40 bg-surface-muted/60 p-3 text-sm" dangerouslySetInnerHTML={{ __html: r.preview.set_stimulus }} />}
                      <ItemPreview number={r.index + 1} itemType={r.preview.item_type} stemHtml={r.preview.stem_html} options={r.preview.options} keyData={r.preview.key}
                        explanation={r.preview.explanation} marks={r.marks} showKey={showKeys} />
                    </Card>
                  ))}
                </section>
              ))}
            </>
          )}
        </div>

        <aside className="flex flex-col gap-5">
          {cov && (
            <SectionCard title="Blueprint coverage" action={cov.within_tolerance ? <Badge tone="success">Within tolerance</Badge> : <Badge tone="warning">Outside</Badge>}>
              <ul className="flex flex-col gap-2 text-sm">
                {cov.rows.map((r) => (
                  <li key={`${r.dimension}:${r.value}`} className="flex items-center gap-2">
                    <span className={cx("size-2 shrink-0 rounded-full", r.status === "ok" ? "bg-success" : "bg-warning")} aria-hidden />
                    <span className="min-w-0 flex-1 truncate">{human(r.value)}</span>
                    <span className="tabular-nums text-muted">{num(r.actual, 0)} / {num(r.target, 0)}</span>
                  </li>
                ))}
              </ul>
              {p.tolerance_reason && <p className="mt-3 rounded-md bg-warning-soft p-2 text-sm">Reason given: {p.tolerance_reason}</p>}
              {editing && <p className="mt-3 text-xs text-subtle">Coverage updates when you save.</p>}
            </SectionCard>
          )}
          <SectionCard title="Sign-off">
            {p.approvals.length === 0 && p.reviews.length === 0 ? <p className="text-sm text-muted">Not submitted yet.</p> : (
              <Timeline items={[
                ...p.reviews.map((r) => ({ at: r.completed_at ?? r.due_on ?? "", title: `${r.moderator_name}${r.is_external ? " (external)" : ""}: ${r.decision ? human(r.decision) : human(r.status)}`, meta: `Moderation · v${r.version}${r.completed_at ? ` · ${formatDate(r.completed_at)}` : r.due_on ? ` · due ${formatDate(r.due_on)}` : ""}`, done: r.status === "completed", current: r.status !== "completed" })),
                ...p.approvals.map((a) => ({ at: a.decided_at, title: `${a.decided_by_name}: ${human(a.decision)}`, meta: `${human(a.stage)} · v${a.version} · ${formatDateTime(a.decided_at)}${a.comment ? ` · “${a.comment}”` : ""}`, done: true, current: false })),
              ].sort((x, y) => (y.at > x.at ? 1 : -1)).map(({ at: _, ...t }) => t)} />
            )}
          </SectionCard>
          <SectionCard title="Versions">
            <ul className="flex flex-col gap-2 text-sm">
              {p.versions.map((v) => (
                <li key={v.id} className="flex items-start gap-2">
                  <Badge tone={v.approved_at ? "success" : v.superseded_at ? "neutral" : "info"}>v{v.version}</Badge>
                  <span className="min-w-0 flex-1 text-muted">{formatDate(v.created_at)}{v.created_by_name ? ` by ${v.created_by_name}` : ""}{v.approved_at ? " · approved" : v.superseded_at ? " · superseded" : ""}
                    <span className="block truncate font-mono text-[11px] text-subtle" title={v.content_hash}>{v.content_hash.slice(0, 16)}…</span></span>
                </li>
              ))}
            </ul>
          </SectionCard>
          {p.sessions.length > 0 && (
            <SectionCard title="Sessions">
              <ul className="flex flex-col gap-1">{p.sessions.map((s) => <li key={s.id}><Link to={`/sessions/${s.id}`} className="flex min-h-10 items-center gap-2 rounded-md px-2 text-sm hover:bg-surface-muted"><span className="flex-1 truncate">{formatDateTime(s.starts_at)}</span><Status value={s.status} /></Link></li>)}</ul>
            </SectionCard>
          )}
        </aside>
      </div>

      {dialog === "submit" && <SubmitDialog p={p} onClose={() => setDialog(null)} onDone={() => { refresh(); setDialog(null); toast("Sent to the moderators"); }} />}
      {dialog === "hod" && <HodDialog p={p} onClose={() => setDialog(null)} onDone={(d) => { refresh(); setDialog(null); toast(d === "approved" ? "Paper approved" : "Returned to the author"); }} />}
      {dialog === "version" && <VersionDialog p={p} onClose={() => setDialog(null)} onDone={() => { refresh(); setDialog(null); toast("New draft version started"); }} />}
      {dialog === "add" && <AddItemsDialog subjectId={p.assessment.subject_id} exclude={new Set(rows.map((r) => r.preview.topic + r.preview.stem_html))}
        onClose={() => setDialog(null)} onAdd={(added) => { setEditing([...(editing ?? rows), ...added]); setDialog(null); }} />}
    </div>
  );
}

function ExportMenu({ paperId, title }: { paperId: string; title: string }) {
  const [busy, setBusy] = useState("");
  const toast = useToast();
  const go = async (variant: string) => {
    setBusy(variant);
    try { await download(`/papers/${paperId}/export.pdf?variant=${variant}`, `${title} (${variant}).pdf`); }
    catch (e) { toast(message(e), "error"); } finally { setBusy(""); }
  };
  return (
    <Select aria-label="Export as PDF" value="" disabled={!!busy} onChange={(e) => e.target.value && void go(e.target.value)} className="w-auto">
      <option value="">{busy ? "Preparing PDF…" : "Export PDF"}</option>
      <option value="print">Print paper</option><option value="large_print">Large print</option>
      <option value="accessible">Accessible (screen reader)</option><option value="memo">Memorandum</option>
    </Select>
  );
}

function SubmitDialog({ p, onClose, onDone }: { p: Paper; onClose: () => void; onDone: () => void }) {
  const internal = useStaff("moderator", p.assessment.subject_id);
  const external = useStaff("external_moderator", p.assessment.subject_id);
  const [mods, setMods] = useState<string[]>([]);
  const [ext, setExt] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const outside = p.version?.coverage && !p.version.coverage.within_tolerance;
  const m = useMutation({ mutationFn: () => post(`/papers/${p.id}/submit-moderation`, { moderator_ids: mods, external_moderator_ids: ext, tolerance_reason: reason || null }), onSuccess: onDone });
  const pick = (list: string[], set: (v: string[]) => void, id: string) => set(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Submit for moderation"
      description="The current version is frozen and each moderator gets a task. Moderators cannot be the paper's author."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={!mods.length || (!!outside && reason.trim().length < 10)} onClick={() => m.mutate()}>Submit</Button></>}>
      <div className="flex flex-col gap-4">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <fieldset><legend className="mb-2 text-sm font-medium">Internal moderators</legend>
          <div className="flex flex-col gap-2">{internal.data?.map((s) => <Checkbox key={s.id} label={`${s.full_name}${s.department ? ` · ${s.department}` : ""}`} checked={mods.includes(s.id)} onChange={() => pick(mods, setMods, s.id)} />)}</div>
        </fieldset>
        {!!external.data?.length && (
          <fieldset><legend className="mb-2 text-sm font-medium">External moderators</legend>
            <div className="flex flex-col gap-2">{external.data.map((s) => <Checkbox key={s.id} label={`${s.full_name}${s.access_expires_at ? ` · access until ${formatDate(s.access_expires_at)}` : ""}`} checked={ext.includes(s.id)} onChange={() => pick(ext, setExt, s.id)} />)}</div>
          </fieldset>
        )}
        {outside && (
          <Field label="Why the paper is outside the blueprint tolerance" required hint="Moderators and the head of department see this.">
            {(f) => <Textarea {...f} rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />}
          </Field>
        )}
      </div>
    </Dialog>
  );
}

function HodDialog({ p, onClose, onDone }: { p: Paper; onClose: () => void; onDone: (d: string) => void }) {
  const [decision, setDecision] = useState<"approved" | "changes_required">("approved");
  const [comment, setComment] = useState("");
  const m = useMutation({ mutationFn: () => post(`/papers/${p.id}/approve`, { decision, comment: comment || null, content_hash: p.version?.content_hash }), onSuccess: () => onDone(decision) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Head of department sign-off"
      description={<>You are signing off version {p.version?.version}, fingerprint <code className="font-mono text-xs">{p.version?.content_hash.slice(0, 16)}…</code>. If anyone changes the paper the fingerprint changes and sign-off is refused.</>}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} variant={decision === "approved" ? "primary" : "danger"} disabled={decision === "changes_required" && comment.trim().length < 3} onClick={() => m.mutate()}>{decision === "approved" ? "Approve paper" : "Return to author"}</Button></>}>
      <div className="flex flex-col gap-4">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <div className="grid grid-cols-2 gap-2">
          {([["approved", "Approve", CheckCircle2], ["changes_required", "Needs changes", Undo2]] as const).map(([v, l, Icon]) => (
            <button key={v} type="button" aria-pressed={decision === v} onClick={() => setDecision(v)}
              className={cx("flex min-h-14 items-center justify-center gap-2 rounded-lg border-2 text-sm font-medium", decision === v ? (v === "approved" ? "border-success bg-success-soft" : "border-danger bg-danger-soft") : "border-border")}>
              <Icon aria-hidden className="size-4" />{l}
            </button>
          ))}
        </div>
        <Field label="Comment" required={decision === "changes_required"}>{(f) => <Textarea {...f} rows={3} value={comment} onChange={(e) => setComment(e.target.value)} />}</Field>
      </div>
    </Dialog>
  );
}

function VersionDialog({ p, onClose, onDone }: { p: Paper; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const m = useMutation({ mutationFn: () => post(`/papers/${p.id}/new-version`, { reason }), onSuccess: onDone });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Start a new version"
      description="The approved version stays on record. The new draft must go through moderation and sign-off again."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={reason.trim().length < 5} onClick={() => m.mutate()}>Start new version</Button></>}>
      {m.isError && <div className="mb-3"><Alert tone="danger">{message(m.error)}</Alert></div>}
      <Field label="Reason" required>{(f) => <Textarea {...f} rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
    </Dialog>
  );
}

function AddItemsDialog({ subjectId, exclude, onClose, onAdd }: { subjectId: string; exclude: Set<string>; onClose: () => void; onAdd: (rows: Row[]) => void }) {
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const list = useQuery({
    queryKey: ["items", "pick", subjectId, q],
    queryFn: () => get<{ items: ItemRow[] }>("/items", { subject_id: subjectId, q: q || undefined, status: "approved", limit: 40 }),
  });
  const inUse = useQuery({ queryKey: ["items", "pick", subjectId, q, "in_use"], queryFn: () => get<{ items: ItemRow[] }>("/items", { subject_id: subjectId, q: q || undefined, status: "in_use", limit: 40 }) });
  const rows = [...(list.data?.items ?? []), ...(inUse.data?.items ?? [])];
  const add = async () => {
    setBusy(true);
    try {
      const details = await Promise.all(picked.map((id) => get<ItemDetail>(`/items/${id}`)));
      onAdd(details.map((d) => ({
        question_version_id: d.current.id, marks: d.current.marks, locked: false, shuffle_group: null,
        section: ["mcq_single", "mcq_multi", "true_false", "matching", "ordering", "numeric", "fill_blank"].includes(d.item_type) ? "Section A: Objective" : "Section B: Written",
        preview: { id: d.id, position: 0, section: null, marks: d.current.marks, locked: false, shuffle_group: null, version_id: d.current.id, version: d.current.version,
          stem_html: d.current.stem_html, item_type: d.item_type, topic: d.topic, outcome_code: d.outcome_code, cognitive_level: d.cognitive_level, item_status: d.status,
          options: d.current.options, key: d.current.key, explanation: d.current.explanation, rubric_id: d.current.rubric_id,
          auto_markable: !["long", "calculation", "upload"].includes(d.item_type), set_title: null, set_stimulus: null },
      })));
    } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Add items from the bank" wide description="Only approved items for this subject can go on a paper."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy} disabled={!picked.length} onClick={() => void add()}>Add {picked.length || ""} item{picked.length === 1 ? "" : "s"}</Button></>}>
      <label className="relative mb-3 block">
        <span className="sr-only">Search</span>
        <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle" />
        <Input className="pl-9" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search approved items" />
      </label>
      <ul className="flex max-h-[50vh] flex-col gap-1.5 overflow-y-auto">
        {rows.filter((r) => !exclude.has(r.topic + r.excerpt)).map((r) => (
          <li key={r.id}>
            <label className={cx("flex cursor-pointer items-start gap-3 rounded-lg border p-3", picked.includes(r.id) ? "border-primary bg-primary-soft/50" : "border-border hover:bg-surface-muted")}>
              <input type="checkbox" className="mt-1 size-4 accent-[var(--color-primary)]" checked={picked.includes(r.id)} onChange={() => setPicked((p) => (p.includes(r.id) ? p.filter((x) => x !== r.id) : [...p, r.id]))} />
              <span className="min-w-0 flex-1">
                <span className="block text-xs text-muted">{TYPE_LABEL[r.item_type]} · {num(r.marks)} marks · {r.topic}{r.times_used ? ` · used ${r.times_used}×` : ""}</span>
                <span className="line-clamp-2 text-sm">{r.excerpt}</span>
              </span>
            </label>
          </li>
        ))}
        {list.isSuccess && rows.length === 0 && <li className="p-4 text-center text-sm text-muted">No approved items match.</li>}
      </ul>
    </Dialog>
  );
}
