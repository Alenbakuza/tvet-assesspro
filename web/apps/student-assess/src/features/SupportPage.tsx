import { get, post, upload } from "@assess/api-client";
import { statusLabel, useTranslation } from "@assess/i18n";
import { Alert, Badge, Button, Card, Dialog, EmptyState, Field, Input, PageHeader, Select, Textarea, useToast } from "@assess/ui";
import { formatDate } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Accessibility, FileUp, HandHeart, Plus } from "lucide-react";
import { useState } from "react";
import { message } from "../lib/errors";
import { KINDS, type MyAccommodation } from "../lib/types";
import { QueryView } from "../lib/ui";

const describe = (a: MyAccommodation) => {
  const v = a.value ?? {};
  if (a.kind === "extra_time" && v.pct) return `${v.pct}% more time`;
  if (a.kind === "rest_breaks" && v.minutes) return `${v.minutes} minutes of rest breaks`;
  if (a.kind === "large_font" && v.scale) return `Text at ${Math.round(Number(v.scale) * 100)}%`;
  return null;
};

/** ST-05 accommodations: what is approved, what is pending, and a request to the accessibility office. */
export function SupportPage() {
  const { t } = useTranslation();
  const [asking, setAsking] = useState(false);
  const q = useQuery({ queryKey: ["me", "accommodations"], queryFn: () => get<MyAccommodation[]>("/me/accommodations") });
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title={t("student.accommodations")} subtitle={t("student.accommodationsIntro")}
        actions={<Button icon={<Plus aria-hidden className="size-4" />} onClick={() => setAsking(true)}>{t("student.requestSupport")}</Button>} />
      <QueryView query={q}>{(list) => !list.length ? (
        <EmptyState icon={<HandHeart aria-hidden className="size-8" />} title="No support on record" action={<Button variant="secondary" onClick={() => setAsking(true)}>{t("student.requestSupport")}</Button>}>
          Extra time, a reader, large print and other support are available if a disability, injury or condition affects how you write exams.
        </EmptyState>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">
          {list.map((a) => (
            <li key={a.id}><Card className="flex h-full gap-4 p-5">
              <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-primary-soft text-primary"><Accessibility aria-hidden className="size-5" /></span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2"><p className="font-semibold">{KINDS[a.kind] ?? a.kind}</p><Badge tone={a.status === "active" || a.status === "approved" ? "success" : a.status === "rejected" ? "warning" : "info"}>{statusLabel(t, a.status)}</Badge></div>
                {describe(a) && <p className="text-sm">{describe(a)}</p>}
                <p className="text-sm text-muted">From {formatDate(a.valid_from)}{a.valid_to ? ` to ${formatDate(a.valid_to)}` : ""}</p>
                {a.decision_reason && <p className="mt-2 rounded-lg bg-surface-muted p-2 text-sm">{a.decision_reason}</p>}
              </div>
            </Card></li>
          ))}
        </ul>
      )}</QueryView>
      <Card className="p-5 text-sm text-muted"><p className="font-medium text-text">Your information is private</p>Only the accessibility office sees the reason and documents. Invigilators and markers only see the support to apply, never why.</Card>
      {asking && <RequestDialog onClose={() => setAsking(false)} />}
    </div>
  );
}

function RequestDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const [kind, setKind] = useState("extra_time");
  const [notes, setNotes] = useState("");
  const [pct, setPct] = useState("25");
  const [file, setFile] = useState<{ id: string; name: string } | null>(null);
  const [upErr, setUpErr] = useState<string | null>(null);
  const m = useMutation({
    mutationFn: () => post("/me/accommodation-requests", { kind, notes, value: kind === "extra_time" ? { pct: Number(pct) } : {}, evidence_file_id: file?.id ?? null }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["me", "accommodations"] }); toast(t("student.requestSent"), "success"); onClose(); },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t("student.requestSupport")} description="The accessibility office reviews requests within five working days and lets you know."
      footer={<><Button variant="secondary" onClick={onClose}>{t("common.cancel")}</Button><Button loading={m.isPending} disabled={notes.trim().length < 10} onClick={() => m.mutate()}>Send request</Button></>}>
      <div className="flex flex-col gap-4">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <Field label={t("student.requestKind")}>{(f) => <Select {...f} value={kind} onChange={(e) => setKind(e.target.value)}>{Object.entries(KINDS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>}</Field>
        {kind === "extra_time" && <Field label="How much extra time do you need?" hint="Usually 25% or 33%. The office confirms the amount.">{(f) => <Select {...f} value={pct} onChange={(e) => setPct(e.target.value)}>{["10", "25", "33", "50"].map((p) => <option key={p} value={p}>{p}%</option>)}</Select>}</Field>}
        <Field label={t("student.requestNotes")} hint="At least 10 characters.">{(f) => <Textarea {...f} rows={4} value={notes} onChange={(e) => setNotes(e.target.value)} />}</Field>
        <div>
          <p className="mb-1 text-sm font-medium">Medical or psychological report (optional)</p>
          {file ? <p className="flex items-center gap-2 text-sm"><FileUp aria-hidden className="size-4" />{file.name}<button type="button" className="ml-2 text-primary underline" onClick={() => setFile(null)}>Remove</button></p> : (
            <Input type="file" accept=".pdf,image/*" aria-label="Upload a report" onChange={async (e) => { const f = e.target.files?.[0]; if (!f) return; setUpErr(null); try { const u = await upload(f, "evidence"); setFile({ id: u.file_id, name: f.name }); } catch (er) { setUpErr(message(er)); } }} />
          )}
          {upErr && <p className="mt-1 text-sm text-danger">{upErr}</p>}
        </div>
      </div>
    </Dialog>
  );
}
