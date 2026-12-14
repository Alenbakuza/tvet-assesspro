import { del, get, post, put } from "@assess/api-client";
import { Alert, Badge, Button, Card, Checkbox, DataTable, Dialog, EmptyState, Field, Input, PageHeader, SectionCard, Select, Skeleton, Textarea, useToast, type ColumnDef } from "@assess/ui";
import { formatDate, formatDateTime, human } from "@assess/utils";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarRange, CheckCircle2, Monitor, Plus, ShieldCheck, Trash2, TriangleAlert } from "lucide-react";
import { useMemo, useState } from "react";
import { message } from "../../lib/errors";
import { usePeriods, useSubjects } from "../../lib/refs";

/* ---------------------------------------------------------------- X-01 venues */

interface Venue { id: string; campus_id: string; campus_name: string; name: string; kind: string; capacity: number; accessible: boolean; active: boolean; layout_cols: number; workstations: number; ready: number; row_version: number }

/** X-01: venues, their seat layout and lab workstations. */
export function VenuesPage() {
  const q = useQuery({ queryKey: ["admin", "venues"], queryFn: () => get<Venue[]>("/admin/venues") });
  const [editing, setEditing] = useState<Venue | "new" | null>(null);
  const [ws, setWs] = useState<Venue | null>(null);
  const campuses = Array.from(new Set(q.data?.map((v) => v.campus_name) ?? []));
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Venues" subtitle="Rooms where exams are written. Computer labs have registered workstations that report readiness before each session."
        actions={<Button icon={<Plus aria-hidden className="size-4" />} onClick={() => setEditing("new")}>Add venue</Button>} />
      {q.isPending ? <Skeleton className="h-48" /> : campuses.map((c) => (
        <section key={c} className="flex flex-col gap-2">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-subtle">{c}</h2>
          <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {q.data!.filter((v) => v.campus_name === c).map((v) => (
              <li key={v.id} className="flex flex-col gap-3 rounded-[var(--radius-card)] border border-border bg-surface p-5 shadow-[var(--shadow-card)]">
                <div className="flex items-start gap-3">
                  <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-primary-soft text-primary"><Monitor aria-hidden className="size-5" /></span>
                  <div className="min-w-0 flex-1"><p className="font-semibold">{v.name}</p><p className="text-sm text-muted">{human(v.kind)} · {v.capacity} seats · {v.layout_cols} per row</p></div>
                  {!v.active && <Badge>Inactive</Badge>}
                </div>
                <div className="flex flex-wrap gap-1.5">{v.accessible && <Badge tone="info">Wheelchair accessible</Badge>}{v.kind === "computer_lab" && <Badge tone={v.workstations >= v.capacity ? "success" : "warning"}>{v.workstations} workstations</Badge>}</div>
                <div className="mt-auto flex gap-2"><Button size="sm" variant="secondary" onClick={() => setEditing(v)}>Edit</Button>{v.kind === "computer_lab" && <Button size="sm" variant="ghost" onClick={() => setWs(v)}>Register workstations</Button>}</div>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {editing && <VenueDialog v={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {ws && <WorkstationsDialog v={ws} onClose={() => setWs(null)} />}
    </div>
  );
}

function VenueDialog({ v, onClose }: { v: Venue | null; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const campuses = useQuery({ queryKey: ["ref", "campuses"], queryFn: () => get<Array<{ id: string; name: string }>>("/reference/campuses") });
  const [f, setF] = useState({ campus_id: v?.campus_id ?? "", name: v?.name ?? "", kind: v?.kind ?? "computer_lab", capacity: String(v?.capacity ?? 30), layout_cols: String(v?.layout_cols ?? 6), accessible: v?.accessible ?? true, active: v?.active ?? true });
  const m = useMutation({
    mutationFn: () => {
      const body = { ...f, campus_id: f.campus_id || campuses.data?.[0]?.id, capacity: Number(f.capacity), layout_cols: Number(f.layout_cols) };
      return v ? put(`/admin/venues/${v.id}`, body, { ifMatch: v.row_version }) : post("/admin/venues", body);
    },
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["admin", "venues"] }); void qc.invalidateQueries({ queryKey: ["ref", "venues"] }); toast("Venue saved"); onClose(); },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={v ? `Edit ${v.name}` : "Add a venue"}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={!f.name.trim()} onClick={() => m.mutate()}>Save</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        {m.isError && <div className="sm:col-span-2"><Alert tone="danger">{message(m.error)}</Alert></div>}
        <Field label="Name" className="sm:col-span-2">{(p) => <Input {...p} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />}</Field>
        <Field label="Campus">{(p) => <Select {...p} value={f.campus_id || campuses.data?.[0]?.id || ""} onChange={(e) => setF({ ...f, campus_id: e.target.value })}>{campuses.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>}</Field>
        <Field label="Kind">{(p) => <Select {...p} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{["computer_lab", "hall", "classroom"].map((k) => <option key={k} value={k}>{human(k)}</option>)}</Select>}</Field>
        <Field label="Seats">{(p) => <Input {...p} inputMode="numeric" value={f.capacity} onChange={(e) => setF({ ...f, capacity: e.target.value.replace(/\D/g, "") })} />}</Field>
        <Field label="Seats per row">{(p) => <Input {...p} inputMode="numeric" value={f.layout_cols} onChange={(e) => setF({ ...f, layout_cols: e.target.value.replace(/\D/g, "") })} />}</Field>
        <Checkbox label="Wheelchair accessible" checked={f.accessible} onChange={(e) => setF({ ...f, accessible: e.target.checked })} />
        <Checkbox label="In use" checked={f.active} onChange={(e) => setF({ ...f, active: e.target.checked })} />
      </div>
    </Dialog>
  );
}

function WorkstationsDialog({ v, onClose }: { v: Venue; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [count, setCount] = useState(String(v.capacity));
  const [prefix, setPrefix] = useState(v.name.split(" ").pop()?.slice(0, 1) ?? "W");
  const m = useMutation({ mutationFn: () => post(`/admin/venues/${v.id}/workstations`, { count: Number(count), prefix }), onSuccess: () => { void qc.invalidateQueries({ queryKey: ["admin", "venues"] }); toast("Workstations registered"); onClose(); } });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`Workstations in ${v.name}`} description="Each workstation gets a label and a seat number. The exam client on that machine is enrolled with its label."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} onClick={() => m.mutate()}>Register</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        {m.isError && <div className="sm:col-span-2"><Alert tone="danger">{message(m.error)}</Alert></div>}
        <Field label="How many">{(p) => <Input {...p} inputMode="numeric" value={count} onChange={(e) => setCount(e.target.value.replace(/\D/g, ""))} />}</Field>
        <Field label="Label prefix" hint={`Labels like ${prefix}-01`}>{(p) => <Input {...p} value={prefix} onChange={(e) => setPrefix(e.target.value.toUpperCase().slice(0, 4))} />}</Field>
      </div>
    </Dialog>
  );
}

/* ---------------------------------------------------------------- X-02 calendar */

interface CalEntry { id: string; name: string; kind: string; starts_on: string; ends_on: string; period_name: string | null }
const KIND_TONE: Record<string, string> = { exam_window: "bg-primary", marking: "bg-accent", results_release: "bg-success", appeal_window: "bg-warning", supplementary: "bg-highlight" };

/** X-02: the examination calendar for the period, drawn as a timeline. */
export function CalendarPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["admin", "calendar"], queryFn: () => get<CalEntry[]>("/admin/calendar") });
  const [adding, setAdding] = useState(false);
  const remove = useMutation({ mutationFn: (id: string) => del(`/admin/calendar/${id}`), onSuccess: () => { void qc.invalidateQueries({ queryKey: ["admin", "calendar"] }); toast("Removed"); } });
  const rows = q.data ?? [];
  const min = Math.min(...rows.map((r) => Date.parse(r.starts_on)));
  const max = Math.max(...rows.map((r) => Date.parse(r.ends_on) + 86400_000));
  const span = Math.max(1, max - min);
  const today = Date.now();
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Examination calendar" subtitle="Windows that drive deadlines: when exams run, when marking must finish, when results go out and how long appeals stay open."
        actions={<Button icon={<Plus aria-hidden className="size-4" />} onClick={() => setAdding(true)}>Add window</Button>} />
      {q.isPending ? <Skeleton className="h-48" /> : !rows.length ? <EmptyState icon={<CalendarRange aria-hidden className="size-8" />} title="No calendar yet" /> : (
        <Card className="p-5">
          <div className="relative flex flex-col gap-3">
            {today > min && today < max && <span className="absolute inset-y-0 z-10 w-px bg-danger" style={{ left: `calc(12rem + (100% - 12rem) * ${(today - min) / span})` }} aria-label="Today"><span className="absolute -top-5 -translate-x-1/2 text-[10px] font-semibold text-danger">Today</span></span>}
            {rows.map((r) => {
              const left = (Date.parse(r.starts_on) - min) / span;
              const width = (Date.parse(r.ends_on) + 86400_000 - Date.parse(r.starts_on)) / span;
              return (
                <div key={r.id} className="grid grid-cols-[12rem_1fr] items-center gap-0">
                  <div className="flex items-center gap-1 pr-3"><span className="min-w-0 flex-1"><span className="block truncate text-sm font-medium">{r.name}</span><span className="text-xs text-muted">{formatDate(r.starts_on)} – {formatDate(r.ends_on)}</span></span>
                    <Button size="sm" variant="ghost" aria-label={`Remove ${r.name}`} onClick={() => remove.mutate(r.id)}><Trash2 className="size-3.5" /></Button></div>
                  <div className="relative h-8 rounded bg-surface-muted/60"><span className={`absolute inset-y-1 rounded ${KIND_TONE[r.kind] ?? "bg-subtle"}`} style={{ left: `${left * 100}%`, width: `max(6px, ${width * 100}%)` }} title={human(r.kind)} /></div>
                </div>
              );
            })}
          </div>
          <div className="mt-4 flex flex-wrap gap-3 text-xs text-muted">{Object.entries(KIND_TONE).map(([k, c]) => <span key={k} className="inline-flex items-center gap-1.5"><span className={`size-2.5 rounded-sm ${c}`} />{human(k)}</span>)}</div>
        </Card>
      )}
      {adding && <CalendarDialog onClose={() => setAdding(false)} />}
    </div>
  );
}

function CalendarDialog({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const periods = usePeriods();
  const [f, setF] = useState({ name: "", kind: "exam_window", starts_on: "", ends_on: "", period_id: "" });
  const m = useMutation({ mutationFn: () => post("/admin/calendar", { ...f, period_id: f.period_id || periods.data?.find((p) => p.current)?.id || null }), onSuccess: () => { void qc.invalidateQueries({ queryKey: ["admin", "calendar"] }); onClose(); } });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Add a calendar window"
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={!f.name || !f.starts_on || !f.ends_on} onClick={() => m.mutate()}>Add</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        {m.isError && <div className="sm:col-span-2"><Alert tone="danger">{message(m.error)}</Alert></div>}
        <Field label="Name" className="sm:col-span-2">{(p) => <Input {...p} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />}</Field>
        <Field label="Kind">{(p) => <Select {...p} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{Object.keys(KIND_TONE).map((k) => <option key={k} value={k}>{human(k)}</option>)}</Select>}</Field>
        <Field label="Period">{(p) => <Select {...p} value={f.period_id} onChange={(e) => setF({ ...f, period_id: e.target.value })}><option value="">Current period</option>{periods.data?.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</Select>}</Field>
        <Field label="From">{(p) => <Input {...p} type="date" value={f.starts_on} onChange={(e) => setF({ ...f, starts_on: e.target.value })} />}</Field>
        <Field label="To">{(p) => <Input {...p} type="date" value={f.ends_on} onChange={(e) => setF({ ...f, ends_on: e.target.value })} />}</Field>
      </div>
    </Dialog>
  );
}

/* ---------------------------------------------------------------- X-03 grading */

interface Scale { id: string; name: string; effective_from: string; boundaries: Array<{ min: string; label: string; symbol: string }>; pass_symbols?: string[]; pass_pct?: string }
interface Seb { id: string; name: string; settings: Record<string, unknown>; active: boolean; config_hash: string; created_at: string }

/** X-03: grade scales and the lockdown-browser profiles used in labs. */
export function GradingPage() {
  const scales = useQuery({ queryKey: ["admin", "scales"], queryFn: () => get<Scale[]>("/admin/grade-scales") });
  const seb = useQuery({ queryKey: ["admin", "seb"], queryFn: () => get<Seb[]>("/admin/seb-configs") });
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Grading and lockdown" subtitle="Symbol boundaries used when results are calculated, and Safe Exam Browser profiles for computer labs." />
      <div className="grid gap-5 xl:grid-cols-2">
        {scales.data?.map((s) => (
          <SectionCard key={s.id} title={s.name} action={<Badge>From {formatDate(s.effective_from)}</Badge>}>
            <ul className="flex flex-col gap-1.5">
              {[...s.boundaries].sort((a, b) => Number(b.min) - Number(a.min)).map((b, i, arr) => (
                <li key={b.symbol} className="grid grid-cols-[3rem_1fr_auto] items-center gap-3 text-sm">
                  <span className="grid h-8 place-items-center rounded-md bg-primary-soft font-semibold text-primary">{b.symbol}</span>
                  <span>{b.label}</span>
                  <span className="tabular-nums text-muted">{b.min}%{i > 0 ? ` – ${Number(arr[i - 1]!.min) - 1}%` : " and above"}</span>
                </li>
              ))}
            </ul>
          </SectionCard>
        ))}
        {seb.data?.map((c) => (
          <SectionCard key={c.id} title={c.name} icon={ShieldCheck} action={c.active ? <Badge tone="success">Active</Badge> : <Badge>Inactive</Badge>}>
            <dl className="grid grid-cols-2 gap-2 text-sm">
              {Object.entries(c.settings).map(([k, v]) => <div key={k} className="rounded-md bg-surface-muted/60 px-2.5 py-1.5"><dt className="text-xs text-subtle">{k.replace(/([A-Z])/g, " $1").toLowerCase()}</dt><dd className="font-medium">{Array.isArray(v) ? v.join(", ") : String(v)}</dd></div>)}
            </dl>
            <p className="mt-3 break-all font-mono text-[11px] text-subtle">Config key {c.config_hash}</p>
          </SectionCard>
        ))}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- X-04 staff */

interface Staff { id: string; staff_no: string; full_name: string; email: string; roles: string[]; department: string | null; subject_ids: string[]; access_expires_at: string | null; active: boolean }
const ROLES = ["lecturer", "moderator", "external_moderator", "hod", "exam_officer", "invigilator", "marker", "accessibility_officer", "integrity_officer", "analyst", "information_officer", "administrator"];

/** X-04: staff roles and subject scope. Roles come from the college directory; this adds assessment roles and expiry for externals. */
export function StaffPage() {
  const [q, setQ] = useState("");
  const list = useQuery({ queryKey: ["admin", "staff", q], queryFn: () => get<Staff[]>("/admin/staff", { q: q || undefined }) });
  const [editing, setEditing] = useState<Staff | null>(null);
  const subjects = useSubjects();
  const code = new Map(subjects.data?.map((s) => [s.id, s.code]));
  const cols = useMemo<Array<ColumnDef<Staff, any>>>(() => [
    { accessorKey: "full_name", header: "Name", cell: (c) => <span><span className="font-medium">{c.getValue()}</span><span className="block text-xs text-muted">{c.row.original.staff_no}</span></span> },
    { accessorKey: "roles", header: "Roles", enableSorting: false, cell: (c) => <span className="flex flex-wrap gap-1">{(c.getValue() as string[]).map((r) => <Badge key={r}>{human(r)}</Badge>)}</span> },
    { accessorKey: "subject_ids", header: "Subjects", enableSorting: false, cell: (c) => <span className="text-sm text-muted">{(c.getValue() as string[]).map((s) => code.get(s) ?? "…").join(", ") || "—"}</span> },
    { accessorKey: "access_expires_at", header: "Access until", cell: (c) => c.getValue() ? formatDate(c.getValue()) : <span className="text-subtle">No expiry</span> },
    { accessorKey: "active", header: "Status", cell: (c) => c.getValue() ? <Badge tone="success">Active</Badge> : <Badge>Inactive</Badge> },
  ], [code]);
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Staff and roles" subtitle="Who can do what. Every change is audited; external moderators need an access end date." />
      <Input className="max-w-sm" aria-label="Search staff" placeholder="Search by name or staff number" value={q} onChange={(e) => setQ(e.target.value)} />
      {list.isPending ? <Skeleton className="h-64" /> : <DataTable data={list.data ?? []} columns={cols} caption="Staff" onRowClick={setEditing} rowLabel={(r) => `Edit ${r.full_name}`} />}
      {editing && <StaffDialog s={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}

function StaffDialog({ s, onClose }: { s: Staff; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const subjects = useSubjects();
  const [roles, setRoles] = useState(s.roles);
  const [subs, setSubs] = useState(s.subject_ids);
  const [exp, setExp] = useState(s.access_expires_at?.slice(0, 10) ?? "");
  const [active, setActive] = useState(s.active);
  const m = useMutation({ mutationFn: () => put(`/admin/staff/${s.id}`, { roles, subject_ids: subs, access_expires_at: exp || null, active }), onSuccess: () => { void qc.invalidateQueries({ queryKey: ["admin", "staff"] }); toast("Saved"); onClose(); } });
  const tog = (list: string[], set: (v: string[]) => void, v: string) => set(list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={s.full_name} description={s.email} wide
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} onClick={() => m.mutate()}>Save</Button></>}>
      <div className="flex flex-col gap-4">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <fieldset><legend className="mb-2 text-sm font-medium">Roles</legend><div className="grid gap-2 sm:grid-cols-3">{ROLES.map((r) => <Checkbox key={r} label={human(r)} checked={roles.includes(r)} onChange={() => tog(roles, setRoles, r)} />)}</div></fieldset>
        <fieldset><legend className="mb-2 text-sm font-medium">Subjects</legend><div className="grid gap-2 sm:grid-cols-2">{subjects.data?.map((x) => <Checkbox key={x.id} label={`${x.code} · ${x.name}`} checked={subs.includes(x.id)} onChange={() => tog(subs, setSubs, x.id)} />)}</div></fieldset>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Access until" hint={roles.includes("external_moderator") ? "Required for external moderators." : undefined}>{(p) => <Input {...p} type="date" value={exp} onChange={(e) => setExp(e.target.value)} />}</Field>
          <div className="pt-7"><Checkbox label="Account active" checked={active} onChange={(e) => setActive(e.target.checked)} /></div>
        </div>
      </div>
    </Dialog>
  );
}

/* ---------------------------------------------------------------- X-05 settings */

interface Setting { key: string; value: unknown; default: unknown; history: Array<{ value: unknown; effective_from: string | null; reason: string; at: string; by: string }> }

/** X-05: policy parameters. Changes need a reason, can be dated, and keep their history. */
export function SettingsPage() {
  const q = useQuery({ queryKey: ["admin", "settings"], queryFn: () => get<Setting[]>("/admin/settings") });
  const [editing, setEditing] = useState<Setting | null>(null);
  const groups = (q.data ?? []).reduce<Record<string, Setting[]>>((acc, s) => { (acc[s.key.split(".")[0]!] ??= []).push(s); return acc; }, {});
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Settings" subtitle="Rules the system enforces. Each change is recorded with who made it and why." />
      {q.isPending ? <Skeleton className="h-64" /> : Object.entries(groups).map(([g, rows]) => (
        <SectionCard key={g} title={human(g)}>
          <ul className="divide-y divide-border">
            {rows.map((s) => (
              <li key={s.key} className="flex flex-wrap items-center gap-3 py-2.5">
                <span className="min-w-0 flex-1"><span className="block text-sm font-medium">{human(s.key.split(".").slice(1).join("_"))}</span><span className="font-mono text-xs text-subtle">{s.key}</span></span>
                <span className="font-mono text-sm">{typeof s.value === "object" ? `${Array.isArray(s.value) ? s.value.length : Object.keys(s.value as object).length} entries` : String(s.value)}</span>
                {JSON.stringify(s.value) !== JSON.stringify(s.default) && <Badge tone="info">Changed</Badge>}
                {typeof s.value !== "object" && <Button size="sm" variant="ghost" onClick={() => setEditing(s)}>Change</Button>}
              </li>
            ))}
          </ul>
        </SectionCard>
      ))}
      {editing && <SettingDialog s={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}

function SettingDialog({ s, onClose }: { s: Setting; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [value, setValue] = useState(String(s.value));
  const [from, setFrom] = useState("");
  const [reason, setReason] = useState("");
  const parsed = typeof s.default === "number" ? Number(value) : typeof s.default === "boolean" ? value === "true" : value;
  const m = useMutation({ mutationFn: () => post("/admin/settings", { key: s.key, value: parsed, effective_from: from || null, reason }), onSuccess: () => { void qc.invalidateQueries({ queryKey: ["admin", "settings"] }); toast("Setting changed"); onClose(); } });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={human(s.key.split(".").slice(1).join("_"))} description={`Default ${String(s.default)}.`}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={reason.trim().length < 5} onClick={() => m.mutate()}>Save</Button></>}>
      <div className="flex flex-col gap-3">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <Field label="Value">{(p) => typeof s.default === "boolean" ? <Select {...p} value={value} onChange={(e) => setValue(e.target.value)}><option value="true">On</option><option value="false">Off</option></Select> : <Input {...p} value={value} onChange={(e) => setValue(e.target.value)} inputMode={typeof s.default === "number" ? "decimal" : undefined} />}</Field>
        <Field label="Takes effect" hint="Leave empty for immediately.">{(p) => <Input {...p} type="date" value={from} onChange={(e) => setFrom(e.target.value)} />}</Field>
        <Field label="Reason" required>{(p) => <Textarea {...p} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
        {s.history.length > 0 && <div className="text-xs text-muted"><p className="mb-1 font-semibold">History</p>{s.history.slice(0, 5).map((h, i) => <p key={i}>{formatDateTime(h.at)} · {String(h.value)} · {h.by}: {h.reason}</p>)}</div>}
      </div>
    </Dialog>
  );
}

/* ---------------------------------------------------------------- X-06 audit */

interface AuditRow { seq: number; at: string; action: string; resource_kind: string; resource_id: string; outcome: string; detail: Record<string, unknown> | null; reason: string | null; actor_role: string | null; actor: string | null }

/** X-06: the tamper-evident audit log. Entries are hash-chained; "Verify" recomputes the chain. */
export function AuditPage() {
  const [action, setAction] = useState("");
  const [kind, setKind] = useState("");
  const list = useInfiniteQuery({
    queryKey: ["admin", "audit", action, kind], initialPageParam: "",
    queryFn: ({ pageParam }) => get<{ items: AuditRow[]; next_cursor: string | null; total: number }>("/admin/audit", { action: action || undefined, resource_kind: kind || undefined, cursor: pageParam || undefined, limit: 50 }),
    getNextPageParam: (l) => l.next_cursor ?? undefined,
  });
  const verify = useMutation({ mutationFn: () => get<{ ok: boolean; entries: number; broken_at?: number }>("/admin/audit/verify") });
  const rows = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Audit log" subtitle={`${list.data?.pages[0]?.total ?? "…"} entries. Each entry carries a hash of the one before it, so any edit or deletion breaks the chain.`}
        actions={<Button variant="secondary" icon={<ShieldCheck aria-hidden className="size-4" />} loading={verify.isPending} onClick={() => verify.mutate()}>Verify chain</Button>} />
      {verify.data && (verify.data.ok ? <Alert tone="success" title="The chain is intact"><span className="inline-flex items-center gap-1"><CheckCircle2 aria-hidden className="size-4" />{verify.data.entries} entries checked.</span></Alert>
        : <Alert tone="danger" title="The chain is broken"><span className="inline-flex items-center gap-1"><TriangleAlert aria-hidden className="size-4" />First mismatch at entry {verify.data.broken_at}.</span></Alert>)}
      <div className="flex flex-wrap gap-2">
        <Input className="max-w-xs" aria-label="Action" placeholder="Action, e.g. paper.viewed" value={action} onChange={(e) => setAction(e.target.value)} />
        <Select aria-label="Resource" className="max-w-[12rem]" value={kind} onChange={(e) => setKind(e.target.value)}><option value="">Any resource</option>{["paper", "item", "session", "attempt", "result", "appeal", "integrity_case", "accommodation", "admin"].map((k) => <option key={k} value={k}>{human(k)}</option>)}</Select>
      </div>
      <div className="overflow-x-auto rounded-[var(--radius-card)] border border-border bg-surface">
        <table className="w-full min-w-[760px] text-left text-sm">
          <caption className="sr-only">Audit entries</caption>
          <thead className="bg-surface-muted/60 text-xs uppercase tracking-wider text-subtle"><tr><th className="px-4 py-2.5 font-semibold">#</th><th className="px-4 py-2.5 font-semibold">When</th><th className="px-4 py-2.5 font-semibold">Who</th><th className="px-4 py-2.5 font-semibold">Action</th><th className="px-4 py-2.5 font-semibold">Detail</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.seq} className="border-t border-border align-top">
                <td className="px-4 py-2 font-mono text-xs text-subtle">{r.seq}</td>
                <td className="whitespace-nowrap px-4 py-2 tabular-nums">{formatDateTime(r.at)}</td>
                <td className="px-4 py-2">{r.actor ?? "System"}{r.actor_role && <span className="block text-xs text-muted">{human(r.actor_role)}</span>}</td>
                <td className="px-4 py-2"><span className="font-mono text-xs">{r.action}</span>{r.outcome !== "success" && <Badge tone="danger" className="ml-2">{r.outcome}</Badge>}<span className="block text-xs text-muted">{human(r.resource_kind)}</span></td>
                <td className="max-w-md px-4 py-2 text-xs text-muted">{r.reason && <span className="block text-text">{r.reason}</span>}{r.detail ? Object.entries(r.detail).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(" · ") : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {list.hasNextPage && <div className="flex justify-center"><Button variant="secondary" loading={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>Show older</Button></div>}
    </div>
  );
}
