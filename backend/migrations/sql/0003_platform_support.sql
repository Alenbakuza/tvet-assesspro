-- Additions to the reference DDL that the build needs. Every change is listed with its reason in
-- docs/spec-deviations.md. The reference tables in 0002 are left untouched except for added columns.

-- ---------------------------------------------------------------------------------------------
-- Platform kernel tables (sections 4.7, 7.1, 8.2)
-- ---------------------------------------------------------------------------------------------
CREATE TABLE assess.outbox_event (
  id uuid PRIMARY KEY,
  source text NOT NULL DEFAULT '/assess',
  type text NOT NULL,
  subject text NOT NULL,
  dataschema text NOT NULL,
  data jsonb NOT NULL,
  correlation_id text,
  traceparent text,
  time timestamptz NOT NULL DEFAULT now(),
  published_at timestamptz,
  attempts integer NOT NULL DEFAULT 0,
  last_error text
);
CREATE INDEX ix_outbox_event_unpublished ON assess.outbox_event (time) WHERE published_at IS NULL;

CREATE TABLE assess.inbox_event (
  consumer text NOT NULL,
  event_id uuid NOT NULL,
  event_type text NOT NULL,
  processed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (consumer, event_id)
);

CREATE TABLE assess.idempotency_key (
  principal_id text NOT NULL,
  endpoint text NOT NULL,
  key text NOT NULL,
  request_hash text NOT NULL,
  response_body jsonb,
  status_code integer,
  expires_at timestamptz NOT NULL,
  PRIMARY KEY (principal_id, endpoint, key)
);

-- ---------------------------------------------------------------------------------------------
-- Items, sets, rubrics and review (FR-AP-QB-06, QB-08, QB-10)
-- ---------------------------------------------------------------------------------------------
CREATE TABLE assess.question_set (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  bank_id uuid NOT NULL REFERENCES assess.question_bank(id),
  title text NOT NULL,
  stimulus_html text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid,
  updated_at timestamptz NOT NULL DEFAULT now(),
  updated_by uuid,
  row_version integer NOT NULL DEFAULT 1
);
ALTER TABLE assess.question ADD CONSTRAINT fk_question_set_id FOREIGN KEY (set_id) REFERENCES assess.question_set(id);
ALTER TABLE assess.question ADD COLUMN set_position smallint;
ALTER TABLE assess.question ADD COLUMN review_flag text;               -- statistics finding that put the item under review
ALTER TABLE assess.question ADD COLUMN reviewer_id uuid REFERENCES core.staff(id);

ALTER TABLE assess.question_version ADD COLUMN rubric_id uuid REFERENCES assess.rubric(id);
ALTER TABLE assess.question_version ADD COLUMN shuffle_options boolean NOT NULL DEFAULT true;
ALTER TABLE assess.question_version ADD COLUMN keywords text[] NOT NULL DEFAULT '{}';
ALTER TABLE assess.question_version ADD COLUMN ai_confirmed_by uuid REFERENCES core.staff(id);
ALTER TABLE assess.question_version ADD COLUMN ai_meta jsonb;
ALTER TABLE assess.question_version ADD COLUMN media jsonb NOT NULL DEFAULT '[]';   -- [{kind, src, alt, decorative}]
ALTER TABLE assess.question_version ADD COLUMN plain_text text NOT NULL DEFAULT '';  -- stem without markup, for search
CREATE INDEX ix_question_version_fts ON assess.question_version USING gin (to_tsvector('simple', plain_text));
CREATE INDEX ix_question_version_trgm ON assess.question_version USING gin (plain_text gin_trgm_ops);
CREATE INDEX ix_question_status ON assess.question (status);

CREATE TABLE assess.item_review (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  question_id uuid NOT NULL REFERENCES assess.question(id),
  version_id uuid NOT NULL REFERENCES assess.question_version(id),
  reviewer_id uuid NOT NULL REFERENCES core.staff(id),
  stage text NOT NULL CHECK (stage IN ('peer', 'moderator')),
  decision text NOT NULL CHECK (decision IN ('comment', 'changes_requested', 'approved')),
  comment text,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_item_review_question ON assess.item_review (question_id, at);

-- ---------------------------------------------------------------------------------------------
-- Assessments, papers and approvals (FR-AP-BP-01..09)
-- ---------------------------------------------------------------------------------------------
ALTER TABLE assess.assessment ADD COLUMN config jsonb NOT NULL DEFAULT '{}';  -- tools, paste, script view, fee, caps
ALTER TABLE assess.assessment ADD COLUMN exam_on date;
ALTER TABLE assess.assessment ADD COLUMN grade_scale_id uuid REFERENCES assess.grade_scale(id);
ALTER TABLE assess.assessment ADD COLUMN is_supplementary boolean NOT NULL DEFAULT false;

ALTER TABLE assess.paper ADD COLUMN title text;
ALTER TABLE assess.paper ADD COLUMN tolerance_reason text;
ALTER TABLE assess.paper_version ADD COLUMN coverage jsonb;
ALTER TABLE assess.paper_version ADD COLUMN exceptions jsonb NOT NULL DEFAULT '[]';
ALTER TABLE assess.paper_version ADD COLUMN memo_complete boolean NOT NULL DEFAULT false;
ALTER TABLE assess.paper_version ADD COLUMN superseded_at timestamptz;
ALTER TABLE assess.paper_item ADD COLUMN locked boolean NOT NULL DEFAULT false;
ALTER TABLE assess.paper_item ADD COLUMN set_id uuid REFERENCES assess.question_set(id);

CREATE TABLE assess.paper_approval (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  paper_version_id uuid NOT NULL REFERENCES assess.paper_version(id),
  stage text NOT NULL CHECK (stage IN ('author', 'moderator', 'external', 'hod', 'break_glass')),
  decided_by uuid NOT NULL REFERENCES core.staff(id),
  decision text NOT NULL CHECK (decision IN ('submitted', 'approved', 'changes_required', 'rejected', 'requested')),
  content_hash bytea NOT NULL,
  comment text,
  decided_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_paper_approval_version ON assess.paper_approval (paper_version_id);

ALTER TABLE assess.moderation_review ADD COLUMN checklist_code text;
ALTER TABLE assess.moderation_review ADD COLUMN summary text;
ALTER TABLE assess.moderation_review ADD COLUMN due_on date;
ALTER TABLE assess.moderation_review ADD COLUMN seed bigint;

-- ---------------------------------------------------------------------------------------------
-- Venues, sessions and delivery (FR-AP-EX, ADR-AP-02, ADR-AP-03)
-- ---------------------------------------------------------------------------------------------
ALTER TABLE assess.venue ADD COLUMN layout_cols smallint NOT NULL DEFAULT 6;
ALTER TABLE assess.workstation ADD COLUMN active boolean NOT NULL DEFAULT true;

ALTER TABLE assess.exam_session ADD COLUMN name text;
ALTER TABLE assess.exam_session ADD COLUMN wrapped_key bytea;            -- data key wrapped by the KMS master key
ALTER TABLE assess.exam_session ADD COLUMN package_file_id uuid REFERENCES core.file(id);
ALTER TABLE assess.exam_session ADD COLUMN paused_at timestamptz;
ALTER TABLE assess.exam_session ADD COLUMN paused_total_sec integer NOT NULL DEFAULT 0;
ALTER TABLE assess.exam_session ADD COLUMN extension_min integer NOT NULL DEFAULT 0;
ALTER TABLE assess.exam_session ADD COLUMN closed_at timestamptz;
ALTER TABLE assess.exam_session ADD COLUMN is_practice boolean NOT NULL DEFAULT false;
ALTER TABLE assess.exam_session ADD CONSTRAINT fk_exam_session_seb_config FOREIGN KEY (seb_config_id) REFERENCES assess.seb_config(id);

ALTER TABLE assess.session_candidate ADD COLUMN token_expires_at timestamptz;
ALTER TABLE assess.session_candidate ADD COLUMN token_used_at timestamptz;
ALTER TABLE assess.session_candidate ADD COLUMN workstation_id uuid REFERENCES assess.workstation(id);
ALTER TABLE assess.session_candidate ADD COLUMN offline_authorised_until timestamptz;
ALTER TABLE assess.session_candidate ADD COLUMN entry_source text NOT NULL DEFAULT 'sis' CHECK (entry_source IN ('sis', 'late_entry', 'manual'));

ALTER TABLE assess.attempt ADD COLUMN individual_extra_min integer NOT NULL DEFAULT 0;
ALTER TABLE assess.attempt ADD COLUMN locked_reason text;
ALTER TABLE assess.attempt ADD COLUMN hand_raised_at timestamptz;
ALTER TABLE assess.attempt ADD COLUMN offline_since timestamptz;
ALTER TABLE assess.attempt ADD COLUMN submit_kind text CHECK (submit_kind IN ('manual', 'auto', 'invigilator'));
ALTER TABLE assess.attempt ADD COLUMN option_orders jsonb;
ALTER TABLE assess.attempt ADD COLUMN interruptions integer NOT NULL DEFAULT 0;

CREATE TABLE assess.session_event (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id uuid NOT NULL REFERENCES assess.exam_session(id),
  action text NOT NULL,
  reason text,
  actor_id uuid,
  detail jsonb,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_session_event_session ON assess.session_event (session_id, at);

CREATE TABLE assess.monitor_alert (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id uuid NOT NULL REFERENCES assess.exam_session(id),
  attempt_id uuid REFERENCES assess.attempt(id),
  kind text NOT NULL CHECK (kind IN ('disconnected', 'left_fullscreen', 'paste_burst', 'hand_raised', 'fast_completion', 'client_rejected', 'offline_lock')),
  detail jsonb,
  raised_at timestamptz NOT NULL DEFAULT now(),
  acknowledged_by uuid,
  acknowledged_at timestamptz
);
CREATE UNIQUE INDEX ux_monitor_alert_open ON assess.monitor_alert (attempt_id, kind) WHERE acknowledged_at IS NULL;

-- Practice tests use the same client but only items from practice banks (FR-AP-EX-15).
CREATE TABLE assess.practice_test (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  subject_id uuid REFERENCES core.subject(id),
  question_version_ids uuid[] NOT NULL,
  duration_min integer NOT NULL DEFAULT 20,
  permitted_tools text[] NOT NULL DEFAULT '{calculator_basic}',
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE assess.practice_result (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  practice_test_id uuid NOT NULL REFERENCES assess.practice_test(id),
  student_id uuid NOT NULL REFERENCES core.student(id),
  client_ref uuid NOT NULL UNIQUE,
  score numeric(7,2) NOT NULL,
  max_score numeric(7,2) NOT NULL,
  completed_at timestamptz NOT NULL
);

-- ---------------------------------------------------------------------------------------------
-- Marking, results, corrections (FR-AP-MK, FR-AP-RS)
-- ---------------------------------------------------------------------------------------------
ALTER TABLE assess.marking_batch ADD COLUMN name text;
ALTER TABLE assess.marking_batch ADD COLUMN seed bigint;
ALTER TABLE assess.marking_assignment ADD COLUMN started_at timestamptz;
ALTER TABLE assess.marking_assignment ADD COLUMN completed_at timestamptz;
ALTER TABLE assess.marking_assignment ADD COLUMN appeal_id uuid REFERENCES assess.appeal(id);
ALTER TABLE assess.marking_assignment ADD COLUMN seconds_spent integer NOT NULL DEFAULT 0;
CREATE UNIQUE INDEX ux_marking_assignment_role ON assess.marking_assignment (batch_id, attempt_id, role) WHERE role IN ('first', 'second');
ALTER TABLE assess.discrepancy ADD COLUMN batch_id uuid REFERENCES assess.marking_batch(id);
ALTER TABLE assess.mark ADD COLUMN flags text[] NOT NULL DEFAULT '{}';
ALTER TABLE assess.mark ADD COLUMN appeal_id uuid REFERENCES assess.appeal(id);
ALTER TABLE assess.mark ADD COLUMN approved_by uuid REFERENCES core.staff(id);

ALTER TABLE assess.result ADD COLUMN components jsonb;
ALTER TABLE assess.result ADD COLUMN result_batch_id uuid REFERENCES assess.result_batch(id);
ALTER TABLE assess.result_batch ADD COLUMN status text NOT NULL DEFAULT 'draft'
  CHECK (status IN ('draft', 'hod_approved', 'approved', 'released'));
ALTER TABLE assess.result_batch ADD COLUMN approved_hod_at timestamptz;
ALTER TABLE assess.result_batch ADD COLUMN approved_exo_at timestamptz;
CREATE UNIQUE INDEX ux_result_batch_one_open ON assess.result_batch (assessment_id) WHERE status <> 'released';

ALTER TABLE assess.sis_export ADD COLUMN kind text NOT NULL DEFAULT 'results' CHECK (kind IN ('results', 'correction'));
ALTER TABLE assess.sis_export ADD COLUMN payload jsonb;
ALTER TABLE assess.sis_export ADD COLUMN acknowledged_count integer NOT NULL DEFAULT 0;
ALTER TABLE assess.sis_export ADD COLUMN exceptions jsonb NOT NULL DEFAULT '[]';
ALTER TABLE assess.sis_export ADD COLUMN attempts integer NOT NULL DEFAULT 0;
ALTER TABLE assess.sis_export ALTER COLUMN result_batch_id DROP NOT NULL;
ALTER TABLE assess.sis_export ADD COLUMN result_correction_id uuid REFERENCES assess.result_correction(id);

-- Corrections are requested by the head of department and approved by the exam officer, so a
-- correction exists before it is approved.
ALTER TABLE assess.result_correction ALTER COLUMN approved_by DROP NOT NULL;
ALTER TABLE assess.result_correction ADD COLUMN requested_by uuid REFERENCES core.staff(id);
ALTER TABLE assess.result_correction ADD COLUMN status text NOT NULL DEFAULT 'pending'
  CHECK (status IN ('pending', 'approved', 'rejected'));
ALTER TABLE assess.result_correction ADD COLUMN note text;
ALTER TABLE assess.result_correction ADD COLUMN approved_at timestamptz;

CREATE TABLE assess.exam_calendar (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  period_id uuid REFERENCES core.academic_period(id),
  kind text NOT NULL CHECK (kind IN ('exam_window', 'marking', 'results_release', 'appeal_window', 'supplementary')),
  starts_on date NOT NULL,
  ends_on date NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid,
  updated_at timestamptz NOT NULL DEFAULT now(),
  updated_by uuid,
  row_version integer NOT NULL DEFAULT 1
);
ALTER TABLE assess.grade_scale ADD COLUMN pass_pct numeric(5,2) NOT NULL DEFAULT 50;

-- ---------------------------------------------------------------------------------------------
-- Accommodations, appeals, integrity (FR-AP-AC, AA, IV)
-- ---------------------------------------------------------------------------------------------
ALTER TABLE assess.accommodation ADD COLUMN source text NOT NULL DEFAULT 'officer' CHECK (source IN ('officer', 'student_request'));
ALTER TABLE assess.accommodation ADD COLUMN notes text;            -- restricted: reason or diagnosis summary
ALTER TABLE assess.accommodation ADD COLUMN decision_reason text;
ALTER TABLE assess.accommodation ADD COLUMN decided_at timestamptz;

ALTER TABLE assess.appeal ADD COLUMN kind text NOT NULL DEFAULT 'appeal' CHECK (kind IN ('query', 'appeal'));
ALTER TABLE assess.appeal ADD COLUMN reference text UNIQUE;
ALTER TABLE assess.appeal ADD COLUMN evidence_file_ids uuid[] NOT NULL DEFAULT '{}';
ALTER TABLE assess.appeal ADD COLUMN decided_at timestamptz;
ALTER TABLE assess.appeal ADD COLUMN decision_note text;
ALTER TABLE assess.appeal ADD COLUMN previous_marks numeric(7,2);
ALTER TABLE assess.appeal ADD COLUMN remark_marks numeric(7,2);
ALTER TABLE assess.appeal ADD COLUMN final_marks numeric(7,2);
CREATE UNIQUE INDEX ux_appeal_one_open_per_result ON assess.appeal (result_id)
  WHERE status NOT IN ('rejected', 'closed');

ALTER TABLE assess.integrity_case ADD COLUMN reference text UNIQUE;
ALTER TABLE assess.integrity_case ADD COLUMN title text;
ALTER TABLE assess.integrity_case ADD COLUMN summary text;
ALTER TABLE assess.integrity_case ADD COLUMN attempt_id uuid REFERENCES assess.attempt(id);
ALTER TABLE assess.integrity_case ADD COLUMN incident_id uuid REFERENCES assess.exam_incident(id);
ALTER TABLE assess.integrity_case ADD COLUMN hearing_at timestamptz;
ALTER TABLE assess.integrity_case ADD COLUMN statements jsonb NOT NULL DEFAULT '[]';
ALTER TABLE assess.integrity_case ADD COLUMN decided_at timestamptz;
ALTER TABLE assess.exam_incident ADD CONSTRAINT fk_exam_incident_case FOREIGN KEY (escalated_case_id) REFERENCES assess.integrity_case(id);

ALTER TABLE assess.similarity_report ADD COLUMN other_attempt_id uuid REFERENCES assess.attempt(id);
ALTER TABLE assess.similarity_report ADD COLUMN paper_item_id uuid REFERENCES assess.paper_item(id);
ALTER TABLE assess.similarity_report ADD COLUMN assessment_id uuid REFERENCES assess.assessment(id);
ALTER TABLE assess.similarity_report ADD COLUMN status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'dismissed', 'case'));
ALTER TABLE assess.anomaly ADD COLUMN reviewed_at timestamptz;
ALTER TABLE assess.anomaly ADD COLUMN session_id uuid REFERENCES assess.exam_session(id);
CREATE UNIQUE INDEX ux_anomaly_attempt_rule ON assess.anomaly (attempt_id, rule);

-- ---------------------------------------------------------------------------------------------
-- Current mark view (ADR-AP-04): the latest entry per attempt, item and role.
-- ---------------------------------------------------------------------------------------------
CREATE VIEW assess.current_mark AS
SELECT DISTINCT ON (m.attempt_id, m.paper_item_id, m.role)
       m.id, m.attempt_id, m.paper_item_id, m.role, m.marker_id, m.marks, m.rubric_levels, m.comment,
       m.reason_code, m.supersedes_id, m.entered_at, m.flags, m.appeal_id
FROM assess.mark m
ORDER BY m.attempt_id, m.paper_item_id, m.role, m.entered_at DESC, m.id DESC;

-- Append-only guards: mark, attempt_event, appeal_event and session_event rows are never changed.
CREATE FUNCTION assess.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% rows are append-only', TG_TABLE_NAME USING ERRCODE = '42501';
END $$;
CREATE TRIGGER trg_mark_append_only BEFORE UPDATE OR DELETE ON assess.mark
  FOR EACH ROW EXECUTE FUNCTION assess.reject_change();
CREATE TRIGGER trg_rubric_score_append_only BEFORE UPDATE OR DELETE ON assess.rubric_score
  FOR EACH ROW EXECUTE FUNCTION assess.reject_change();
CREATE TRIGGER trg_attempt_event_append_only BEFORE UPDATE OR DELETE ON assess.attempt_event
  FOR EACH ROW EXECUTE FUNCTION assess.reject_change();
CREATE TRIGGER trg_appeal_event_append_only BEFORE UPDATE OR DELETE ON assess.appeal_event
  FOR EACH ROW EXECUTE FUNCTION assess.reject_change();
CREATE TRIGGER trg_session_event_append_only BEFORE UPDATE OR DELETE ON assess.session_event
  FOR EACH ROW EXECUTE FUNCTION assess.reject_change();

-- A superseding mark must point at a mark for the same attempt and item, and a human mark can never
-- be superseded by an automatic one (section 6.5).
CREATE FUNCTION assess.check_mark_supersede() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE prev record;
BEGIN
  IF NEW.supersedes_id IS NULL THEN RETURN NEW; END IF;
  SELECT attempt_id, paper_item_id, role INTO prev FROM assess.mark WHERE id = NEW.supersedes_id;
  IF NOT FOUND OR prev.attempt_id <> NEW.attempt_id
     OR prev.paper_item_id IS DISTINCT FROM NEW.paper_item_id THEN
    RAISE EXCEPTION 'a mark can only supersede a mark for the same attempt and item' USING ERRCODE = '23514';
  END IF;
  IF NEW.role = 'auto' AND prev.role <> 'auto' THEN
    RAISE EXCEPTION 'an automatic mark cannot supersede a human mark' USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_mark_supersede BEFORE INSERT ON assess.mark
  FOR EACH ROW EXECUTE FUNCTION assess.check_mark_supersede();

-- updated_at is maintained by a trigger on every business table (section 6.1).
CREATE FUNCTION assess.touch_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  RETURN NEW;
END $$;
DO $$
DECLARE t record;
BEGIN
  FOR t IN SELECT c.table_name FROM information_schema.columns c
           JOIN information_schema.tables tb ON tb.table_schema = c.table_schema AND tb.table_name = c.table_name
           WHERE c.table_schema = 'assess' AND c.column_name = 'updated_at' AND tb.table_type = 'BASE TABLE'
  LOOP
    EXECUTE format('CREATE TRIGGER trg_%s_touch BEFORE UPDATE ON assess.%I FOR EACH ROW EXECUTE FUNCTION assess.touch_updated_at()', t.table_name, t.table_name);
  END LOOP;
END $$;

-- ---------------------------------------------------------------------------------------------
-- Least-privilege application role (section 6.5, 10.4). The API switches to assess_app on connect.
-- mark, rubric_score and attempt_event are insert and select only for this role.
-- ---------------------------------------------------------------------------------------------
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'assess_app') THEN
    CREATE ROLE assess_app NOLOGIN;
  END IF;
END $$;
GRANT USAGE ON SCHEMA assess, core TO assess_app;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA assess TO assess_app;
GRANT DELETE ON assess.idempotency_key, assess.question_tag, assess.blueprint_rule, assess.question_option,
  assess.rubric_criterion, assess.exemplar, assess.moderation_comment, assess.accommodation_grant,
  assess.invigilator_assignment, assess.exam_calendar TO assess_app;
REVOKE UPDATE ON assess.mark, assess.rubric_score, assess.attempt_event, assess.appeal_event, assess.session_event FROM assess_app;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA core TO assess_app;
REVOKE UPDATE ON core.audit_entry FROM assess_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA core TO assess_app;

-- Row-level security on personal data (section 6.1): a student session sees only its own rows.
-- Staff sessions are further narrowed by the policy engine.
CREATE FUNCTION assess.rls_staff() RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT coalesce(current_setting('app.is_staff', true), '') = 'true'
$$;
CREATE FUNCTION assess.rls_student() RETURNS uuid LANGUAGE sql STABLE AS $$
  SELECT nullif(current_setting('app.student_id', true), '')::uuid
$$;
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['result', 'appeal', 'accommodation'] LOOP
    EXECUTE format('ALTER TABLE assess.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY p_%s_access ON assess.%I USING (assess.rls_staff() OR student_id = assess.rls_student()) '
                   'WITH CHECK (assess.rls_staff() OR student_id = assess.rls_student())', t, t);
  END LOOP;
END $$;
