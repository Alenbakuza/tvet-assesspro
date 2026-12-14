-- Stand-in for the shared platform core schema (section 4.2).
--
-- In the Smart TVET programme these tables belong to the platform core (student record service,
-- document service, audit service, notification service, settings). AssessPro runs as a standalone
-- system, so this migration creates a minimal local copy with only the columns AssessPro reads.
-- In a programme deployment this migration is skipped (CORE_SCHEMA_MANAGED_EXTERNALLY=true) and the
-- core read models are synchronised by the student record service instead.

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE SCHEMA IF NOT EXISTS core;

CREATE TABLE core.campus (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text NOT NULL UNIQUE,
  name text NOT NULL
);

CREATE TABLE core.programme (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text NOT NULL UNIQUE,
  name text NOT NULL,
  department text NOT NULL
);

CREATE TABLE core.subject (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text NOT NULL UNIQUE,
  name text NOT NULL,
  level text NOT NULL,
  department text NOT NULL,
  programme_id uuid REFERENCES core.programme(id),
  requires_external_moderation boolean NOT NULL DEFAULT false
);

CREATE TABLE core.academic_period (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL UNIQUE,
  starts_on date NOT NULL,
  ends_on date NOT NULL
);

CREATE TABLE core.staff (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  staff_no text NOT NULL UNIQUE,
  full_name text NOT NULL,
  email text NOT NULL UNIQUE,
  roles text[] NOT NULL DEFAULT '{}',
  campus_ids uuid[] NOT NULL DEFAULT '{}',
  department text,
  subject_ids uuid[] NOT NULL DEFAULT '{}',
  access_expires_at timestamptz,          -- external moderators are time limited (FR-AP-MD-02)
  active boolean NOT NULL DEFAULT true,
  preferred_locale text NOT NULL DEFAULT 'en-ZA'
);

CREATE TABLE core.student (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  student_no text NOT NULL UNIQUE,
  first_name text NOT NULL,
  last_name text NOT NULL,
  campus_id uuid NOT NULL REFERENCES core.campus(id),
  programme_id uuid NOT NULL REFERENCES core.programme(id),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended', 'withdrawn', 'graduated')),
  mobile_e164 text,
  preferred_locale text NOT NULL DEFAULT 'en-ZA'
);

-- Enrolments by subject and period: the student record service's read model, used for entry lists.
CREATE TABLE core.enrolment (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id uuid NOT NULL REFERENCES core.student(id),
  subject_id uuid NOT NULL REFERENCES core.subject(id),
  period_id uuid NOT NULL REFERENCES core.academic_period(id),
  status text NOT NULL DEFAULT 'enrolled' CHECK (status IN ('enrolled', 'withdrawn', 'completed')),
  UNIQUE (student_id, subject_id, period_id)
);

-- Document service stand-in: metadata here, bytes in the local file store.
CREATE TABLE core.file (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_id uuid,
  filename text NOT NULL,
  content_type text NOT NULL,
  size_bytes bigint NOT NULL,
  sha256 text NOT NULL,
  storage_key text NOT NULL,
  classification text NOT NULL DEFAULT 'confidential'
    CHECK (classification IN ('public', 'internal', 'confidential', 'restricted')),
  retention_class text NOT NULL DEFAULT 'operational',
  scan_status text NOT NULL DEFAULT 'clean' CHECK (scan_status IN ('pending', 'clean', 'rejected')),
  legal_hold boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now()
);

-- Audit service stand-in: append-only, hash chained (section 10.6).
CREATE TABLE core.audit_entry (
  seq bigserial PRIMARY KEY,
  id uuid NOT NULL UNIQUE,
  at timestamptz NOT NULL,
  actor_id uuid,
  actor_role text,
  action text NOT NULL,
  resource_kind text NOT NULL,
  resource_id text NOT NULL,
  outcome text NOT NULL DEFAULT 'success',
  detail jsonb,
  reason text,
  request_id text,
  prev_hash text,
  hash text NOT NULL
);
CREATE INDEX ix_audit_entry_resource ON core.audit_entry (resource_kind, resource_id);
CREATE INDEX ix_audit_entry_actor ON core.audit_entry (actor_id, at);

CREATE FUNCTION core.audit_entry_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit entries are append-only' USING ERRCODE = '42501';
END $$;
CREATE TRIGGER trg_audit_entry_immutable BEFORE UPDATE OR DELETE ON core.audit_entry
  FOR EACH ROW EXECUTE FUNCTION core.audit_entry_immutable();

-- Platform parameters with effective dates (section 8.6).
CREATE TABLE core.setting (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  key text NOT NULL,
  value jsonb NOT NULL,
  effective_from timestamptz NOT NULL DEFAULT now(),
  changed_by uuid,
  reason text,
  changed_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (key, effective_from)
);

-- Notification service stand-in: every message the platform would send, shown in the dev inbox and
-- the in-app bell.
CREATE TABLE core.notification (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  person_id uuid NOT NULL,
  person_kind text NOT NULL CHECK (person_kind IN ('student', 'staff')),
  template_id text NOT NULL,
  channel text NOT NULL DEFAULT 'in_app',
  priority text NOT NULL DEFAULT 'normal' CHECK (priority IN ('urgent', 'normal', 'bulk')),
  locale text NOT NULL DEFAULT 'en-ZA',
  params jsonb NOT NULL DEFAULT '{}',
  dedupe_key text UNIQUE,
  link text,
  status text NOT NULL DEFAULT 'delivered',
  created_at timestamptz NOT NULL DEFAULT now(),
  read_at timestamptz
);
CREATE INDEX ix_notification_person ON core.notification (person_id, created_at DESC);
