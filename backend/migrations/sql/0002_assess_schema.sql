-- AssessPro schema exactly as specified in ITS-SAD AssessPro appendix 17.1 (reference DDL).
-- Do not edit: deviations and additions live in 0003_platform_support.sql and docs/spec-deviations.md.
CREATE SCHEMA IF NOT EXISTS assess;
-- A bank of items for a subject.
CREATE TABLE assess.question_bank (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
subject_id uuid NOT NULL,
name text NOT NULL,
owner_id uuid NOT NULL,
visibility text NOT NULL DEFAULT 'department'
CHECK (visibility IN ('private', 'department', 'college')),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_question_bank_subject_id ON assess.question_bank (subject_id);
CREATE INDEX ix_question_bank_owner_id ON assess.question_bank (owner_id);
-- Stable identity of an item.
CREATE TABLE assess.question (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
bank_id uuid NOT NULL,
item_type text NOT NULL
CHECK (item_type IN ('mcq_single', 'mcq_multi', 'true_false', 'matching', 'ordering', 'numeric', 'fill_blank', 'short', 'long', 'calculation', 'upload')),
topic text NOT NULL,
outcome_code text,
cognitive_level text NOT NULL
CHECK (cognitive_level IN ('recall', 'comprehension', 'application', 'analysis', 'evaluation')),
status text NOT NULL DEFAULT 'draft'
CHECK (status IN ('draft', 'in_review', 'approved', 'in_use', 'under_review', 'retired')),
current_version_id uuid,
set_id uuid,
author_id uuid NOT NULL,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_question_bank_id ON assess.question (bank_id);
CREATE INDEX ix_question_topic ON assess.question (topic);
CREATE INDEX ix_question_outcome_code ON assess.question (outcome_code);
CREATE INDEX ix_question_author_id ON assess.question (author_id);
-- An immutable version of an item.
CREATE TABLE assess.question_version (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
question_id uuid NOT NULL,
version integer NOT NULL,
stem_html text NOT NULL,
marks numeric(6,2) NOT NULL,
difficulty_est numeric(3,2),
time_est_sec integer,
language text NOT NULL DEFAULT 'en',
key jsonb,
explanation text,
provenance text NOT NULL DEFAULT 'human'
CHECK (provenance IN ('human', 'ai_draft', 'ai_assisted')),
approved_by uuid,
approved_at timestamptz,
content_hash bytea NOT NULL,
UNIQUE (question_id, version),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_question_version_question_id ON assess.question_version (question_id);
CREATE INDEX ix_question_version_approved_by ON assess.question_version (approved_by);
-- An option of a choice, matching or ordering item.
CREATE TABLE assess.question_option (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
version_id uuid NOT NULL,
position smallint NOT NULL,
label text,
body_html text NOT NULL,
is_correct boolean NOT NULL DEFAULT false,
feedback text,
fixed_position boolean NOT NULL DEFAULT false,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_question_option_version_id ON assess.question_option (version_id);
-- Free tags on items.
CREATE TABLE assess.question_tag (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
question_id uuid NOT NULL,
tag text NOT NULL,
UNIQUE (question_id, tag),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_question_tag_question_id ON assess.question_tag (question_id);
-- A marking rubric.
CREATE TABLE assess.rubric (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
name text NOT NULL,
subject_id uuid,
max_marks numeric(6,2) NOT NULL,
kind text NOT NULL
CHECK (kind IN ('analytic', 'holistic', 'checklist')),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_rubric_subject_id ON assess.rubric (subject_id);
-- A rubric criterion with levels.
CREATE TABLE assess.rubric_criterion (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
rubric_id uuid NOT NULL,
position smallint NOT NULL,
criterion text NOT NULL,
levels jsonb NOT NULL,
weight numeric(4,2) NOT NULL DEFAULT 1,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_rubric_criterion_rubric_id ON assess.rubric_criterion (rubric_id);
-- An exemplar answer at a rubric level.
CREATE TABLE assess.exemplar (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
question_version_id uuid NOT NULL,
level_label text NOT NULL,
answer_text text NOT NULL,
rationale text,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_exemplar_question_version_id ON assess.exemplar (question_version_id);
-- An assessment of a subject in a period.
CREATE TABLE assess.assessment (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
subject_id uuid NOT NULL,
period_id uuid NOT NULL,
name text NOT NULL,
kind text NOT NULL
CHECK (kind IN ('exam', 'test', 'assignment', 'practical', 'portfolio')),
delivery text NOT NULL
CHECK (delivery IN ('computer_lab', 'paper', 'take_home', 'practical')),
weight_pct numeric(5,2) NOT NULL,
total_marks numeric(7,2) NOT NULL,
duration_min integer,
pass_mark_pct numeric(5,2),
ai_suggestions_enabled boolean NOT NULL DEFAULT false,
status text NOT NULL DEFAULT 'planned'
CHECK (status IN ('planned', 'paper_in_progress', 'scheduled', 'written', 'marking', 'approved', 'released')),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_assessment_subject_id ON assess.assessment (subject_id);
CREATE INDEX ix_assessment_period_id ON assess.assessment (period_id);
-- A blueprint for a paper.
CREATE TABLE assess.blueprint (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
assessment_id uuid NOT NULL UNIQUE,
tolerance_pct numeric(4,2) NOT NULL DEFAULT 2,
exclusion_years smallint NOT NULL DEFAULT 2,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
-- A blueprint rule (marks by topic, outcome, level).
CREATE TABLE assess.blueprint_rule (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
blueprint_id uuid NOT NULL,
dimension text NOT NULL
CHECK (dimension IN ('topic', 'outcome', 'cognitive_level', 'item_type')),
value text NOT NULL,
target_marks numeric(6,2) NOT NULL,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_blueprint_rule_blueprint_id ON assess.blueprint_rule (blueprint_id);
-- A paper for an assessment (all versions).
CREATE TABLE assess.paper (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
assessment_id uuid NOT NULL,
form_code text NOT NULL DEFAULT 'A',
status text NOT NULL DEFAULT 'draft'
CHECK (status IN ('draft', 'in_moderation', 'awaiting_hod', 'approved', 'released', 'used', 'archived')),
current_version_id uuid,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_paper_assessment_id ON assess.paper (assessment_id);
-- An immutable version of a paper.
CREATE TABLE assess.paper_version (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
paper_id uuid NOT NULL,
version integer NOT NULL,
content_hash bytea NOT NULL,
memo_file_id uuid,
instructions_html text,
permitted_tools text[],
approved_by uuid,
approved_at timestamptz,
UNIQUE (paper_id, version),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_paper_version_paper_id ON assess.paper_version (paper_id);
CREATE INDEX ix_paper_version_memo_file_id ON assess.paper_version (memo_file_id);
CREATE INDEX ix_paper_version_approved_by ON assess.paper_version (approved_by);
-- An item placed in a paper version.
CREATE TABLE assess.paper_item (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
paper_version_id uuid NOT NULL,
question_version_id uuid NOT NULL,
position integer NOT NULL,
section text,
marks numeric(6,2) NOT NULL,
shuffle_group text,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_paper_item_paper_version_id ON assess.paper_item (paper_version_id);
CREATE INDEX ix_paper_item_question_version_id ON assess.paper_item (question_version_id);
-- A moderation of a paper or a marks batch.
CREATE TABLE assess.moderation_review (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
target_type text NOT NULL
CHECK (target_type IN ('paper_version', 'marking_batch')),
target_id uuid NOT NULL,
moderator_id uuid NOT NULL,
is_external boolean NOT NULL DEFAULT false,
status text NOT NULL DEFAULT 'assigned'
CHECK (status IN ('assigned', 'in_progress', 'completed')),
decision text
CHECK (decision IN ('approved', 'changes_required', 'rejected')),
report_file_id uuid,
completed_at timestamptz,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_moderation_review_target_id ON assess.moderation_review (target_id);
CREATE INDEX ix_moderation_review_moderator_id ON assess.moderation_review (moderator_id);
CREATE INDEX ix_moderation_review_report_file_id ON assess.moderation_review (report_file_id);
-- A comment or checklist answer in a review.
CREATE TABLE assess.moderation_comment (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
review_id uuid NOT NULL,
item_ref text,
check_code text,
answer text
CHECK (answer IN ('yes', 'no', 'na')),
comment text,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_moderation_comment_review_id ON assess.moderation_comment (review_id);
-- Scripts selected for mark moderation.
CREATE TABLE assess.moderation_sample (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
review_id uuid NOT NULL,
attempt_id uuid NOT NULL,
reason text NOT NULL
CHECK (reason IN ('highest', 'lowest', 'borderline', 'fail', 'random')),
seed bigint NOT NULL,
moderator_mark numeric(7,2),
difference numeric(7,2),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_moderation_sample_review_id ON assess.moderation_sample (review_id);
CREATE INDEX ix_moderation_sample_attempt_id ON assess.moderation_sample (attempt_id);
-- An examination venue.
CREATE TABLE assess.venue (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
campus_id uuid NOT NULL,
name text NOT NULL,
kind text NOT NULL
CHECK (kind IN ('computer_lab', 'hall', 'classroom')),
capacity smallint NOT NULL,
accessible boolean NOT NULL DEFAULT false,
active boolean NOT NULL DEFAULT true,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_venue_campus_id ON assess.venue (campus_id);
-- A computer in a lab.
CREATE TABLE assess.workstation (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
venue_id uuid NOT NULL,
label text NOT NULL,
seat_no smallint,
last_readiness_at timestamptz,
readiness jsonb,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_workstation_venue_id ON assess.workstation (venue_id);
-- A sitting of a paper.
CREATE TABLE assess.exam_session (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
paper_version_id uuid,
assessment_id uuid NOT NULL,
venue_id uuid NOT NULL,
starts_at timestamptz NOT NULL,
duration_min integer NOT NULL,
status text NOT NULL DEFAULT 'scheduled'
CHECK (status IN ('scheduled', 'released', 'open', 'started', 'paused', 'closed', 'cancelled')),
started_at timestamptz,
key_released_at timestamptz,
package_object text,
package_sha256 bytea,
seb_config_id uuid,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_exam_session_paper_version_id ON assess.exam_session (paper_version_id);
CREATE INDEX ix_exam_session_assessment_id ON assess.exam_session (assessment_id);
CREATE INDEX ix_exam_session_venue_id ON assess.exam_session (venue_id);
CREATE INDEX ix_exam_session_starts_at ON assess.exam_session (starts_at);
-- A candidate entered for a session.
CREATE TABLE assess.session_candidate (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
session_id uuid NOT NULL,
student_id uuid NOT NULL,
seat_no smallint,
candidate_code text NOT NULL,
extra_minutes smallint NOT NULL DEFAULT 0,
status text NOT NULL DEFAULT 'entered'
CHECK (status IN ('entered', 'present', 'absent', 'withdrawn')),
token_hash bytea,
token_issued_at timestamptz,
form_code text,
UNIQUE (session_id, student_id),
UNIQUE (session_id, candidate_code),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_session_candidate_session_id ON assess.session_candidate (session_id);
CREATE INDEX ix_session_candidate_student_id ON assess.session_candidate (student_id);
-- An invigilator assigned to a session.
CREATE TABLE assess.invigilator_assignment (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
session_id uuid NOT NULL,
staff_id uuid NOT NULL,
role text NOT NULL DEFAULT 'invigilator'
CHECK (role IN ('chief', 'invigilator', 'reader', 'scribe')),
UNIQUE (session_id, staff_id),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_invigilator_assignment_session_id ON assess.invigilator_assignment (session_id);
CREATE INDEX ix_invigilator_assignment_staff_id ON assess.invigilator_assignment (staff_id);
-- A secure exam browser configuration.
CREATE TABLE assess.seb_config (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
name text NOT NULL UNIQUE,
config_hash bytea NOT NULL,
browser_exam_key bytea NOT NULL,
settings jsonb NOT NULL,
active boolean NOT NULL DEFAULT true,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
-- A candidate's sitting.
CREATE TABLE assess.attempt (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
session_candidate_id uuid NOT NULL UNIQUE,
status text NOT NULL DEFAULT 'not_started'
CHECK (status IN ('not_started', 'in_progress', 'offline', 'locked', 'submitted', 'marked', 'absent')),
started_at timestamptz,
ends_at timestamptz,
submitted_at timestamptz,
receipt_ref text UNIQUE,
form_code text,
item_order jsonb,
randomisation_seed bigint,
client_id uuid,
last_seen_at timestamptz,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
-- A candidate's answer to an item (latest revision).
CREATE TABLE assess.response (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
attempt_id uuid NOT NULL,
paper_item_id uuid NOT NULL,
revision integer NOT NULL,
answer jsonb,
answer_text text,
flagged boolean NOT NULL DEFAULT false,
saved_at timestamptz NOT NULL,
time_spent_sec integer,
UNIQUE (attempt_id, paper_item_id),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_response_attempt_id ON assess.response (attempt_id);
CREATE INDEX ix_response_paper_item_id ON assess.response (paper_item_id);
-- Events during an attempt (focus loss, disconnect, paste, time extension).
CREATE TABLE assess.attempt_event (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
attempt_id uuid NOT NULL,
event text NOT NULL,
detail jsonb,
at timestamptz NOT NULL
);
CREATE INDEX ix_attempt_event_attempt_id ON assess.attempt_event (attempt_id);
CREATE INDEX ix_attempt_event_attempt_id_at ON assess.attempt_event (attempt_id, at);
-- Attendance and identity check.
CREATE TABLE assess.attendance (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
session_candidate_id uuid NOT NULL UNIQUE,
arrived_at timestamptz,
identity_checked boolean NOT NULL DEFAULT false,
method text
CHECK (method IN ('qr', 'search', 'manual')),
recorded_by uuid,
note text,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_attendance_recorded_by ON assess.attendance (recorded_by);
-- An incident during a session.
CREATE TABLE assess.exam_incident (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
session_id uuid NOT NULL,
session_candidate_id uuid,
category text NOT NULL
CHECK (category IN ('misconduct', 'disturbance', 'technical', 'medical', 'other')),
description text NOT NULL,
recorded_by uuid NOT NULL,
evidence_file_ids uuid[],
escalated_case_id uuid,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_exam_incident_session_id ON assess.exam_incident (session_id);
CREATE INDEX ix_exam_incident_session_candidate_id ON assess.exam_incident (session_candidate_id);
CREATE INDEX ix_exam_incident_recorded_by ON assess.exam_incident (recorded_by);
-- A set of responses to be marked together.
CREATE TABLE assess.marking_batch (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
assessment_id uuid NOT NULL,
scope jsonb NOT NULL,
status text NOT NULL DEFAULT 'created'
CHECK (status IN ('created', 'in_marking', 'marked', 'compared', 'moderation', 'moderated', 'closed')),
second_marking_pct smallint NOT NULL DEFAULT 10,
discrepancy_threshold numeric(5,2) NOT NULL,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_marking_batch_assessment_id ON assess.marking_batch (assessment_id);
-- Allocation of scripts to a marker.
CREATE TABLE assess.marking_assignment (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
batch_id uuid NOT NULL,
marker_id uuid NOT NULL,
role text NOT NULL
CHECK (role IN ('first', 'second', 'third', 'remark')),
attempt_id uuid NOT NULL,
status text NOT NULL DEFAULT 'assigned'
CHECK (status IN ('assigned', 'in_progress', 'done')),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_marking_assignment_batch_id ON assess.marking_assignment (batch_id);
CREATE INDEX ix_marking_assignment_marker_id ON assess.marking_assignment (marker_id);
CREATE INDEX ix_marking_assignment_attempt_id ON assess.marking_assignment (attempt_id);
-- An append-only mark entry for a response or attempt.
CREATE TABLE assess.mark (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
attempt_id uuid NOT NULL,
paper_item_id uuid,
role text NOT NULL
CHECK (role IN ('auto', 'first', 'second', 'third', 'moderator', 'remark', 'adjustment')),
marker_id uuid,
marks numeric(7,2) NOT NULL,
rubric_levels jsonb,
comment text,
reason_code text,
supersedes_id uuid,
ai_suggestion jsonb,
entered_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_mark_attempt_id ON assess.mark (attempt_id);
CREATE INDEX ix_mark_paper_item_id ON assess.mark (paper_item_id);
CREATE INDEX ix_mark_marker_id ON assess.mark (marker_id);
CREATE INDEX ix_mark_supersedes_id ON assess.mark (supersedes_id);
CREATE INDEX ix_mark_attempt_id_paper_item_id_entered_at ON assess.mark (attempt_id, paper_item_id, entered_at);
-- A criterion-level score within a mark.
CREATE TABLE assess.rubric_score (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
mark_id uuid NOT NULL,
criterion_id uuid NOT NULL,
level_label text NOT NULL,
marks numeric(6,2) NOT NULL
);
CREATE INDEX ix_rubric_score_mark_id ON assess.rubric_score (mark_id);
CREATE INDEX ix_rubric_score_criterion_id ON assess.rubric_score (criterion_id);
-- A difference between markers needing resolution.
CREATE TABLE assess.discrepancy (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
attempt_id uuid NOT NULL,
paper_item_id uuid,
first_mark numeric(7,2) NOT NULL,
second_mark numeric(7,2) NOT NULL,
status text NOT NULL DEFAULT 'open'
CHECK (status IN ('open', 'resolved')),
resolved_by uuid,
final_mark numeric(7,2),
resolution_note text,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_discrepancy_attempt_id ON assess.discrepancy (attempt_id);
CREATE INDEX ix_discrepancy_paper_item_id ON assess.discrepancy (paper_item_id);
CREATE INDEX ix_discrepancy_resolved_by ON assess.discrepancy (resolved_by);
-- Grade boundaries and symbols.
CREATE TABLE assess.grade_scale (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
name text NOT NULL,
effective_from date NOT NULL,
boundaries jsonb NOT NULL,
pass_symbols text[],
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
-- A student's result for an assessment.
CREATE TABLE assess.result (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
assessment_id uuid NOT NULL,
student_id uuid NOT NULL,
attempt_id uuid,
raw_marks numeric(7,2),
percentage numeric(5,2),
symbol text,
status text NOT NULL DEFAULT 'draft'
CHECK (status IN ('draft', 'approved', 'released', 'held', 'corrected')),
hold_reason text,
approved_by uuid,
released_at timestamptz,
UNIQUE (assessment_id, student_id),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_result_assessment_id ON assess.result (assessment_id);
CREATE INDEX ix_result_student_id ON assess.result (student_id);
CREATE INDEX ix_result_attempt_id ON assess.result (attempt_id);
CREATE INDEX ix_result_approved_by ON assess.result (approved_by);
-- A batch of results approved and released together.
CREATE TABLE assess.result_batch (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
assessment_id uuid NOT NULL,
counts jsonb NOT NULL,
approved_by_hod uuid,
approved_by_exo uuid,
released_at timestamptz,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_result_batch_assessment_id ON assess.result_batch (assessment_id);
CREATE INDEX ix_result_batch_approved_by_hod ON assess.result_batch (approved_by_hod);
CREATE INDEX ix_result_batch_approved_by_exo ON assess.result_batch (approved_by_exo);
-- An export to the student information system.
CREATE TABLE assess.sis_export (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
result_batch_id uuid NOT NULL,
status text NOT NULL
CHECK (status IN ('queued', 'sent', 'acknowledged', 'failed')),
file_id uuid,
sent_at timestamptz,
ack_at timestamptz,
error text,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_sis_export_result_batch_id ON assess.sis_export (result_batch_id);
CREATE INDEX ix_sis_export_file_id ON assess.sis_export (file_id);
-- A correction to a released result.
CREATE TABLE assess.result_correction (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
result_id uuid NOT NULL,
previous jsonb NOT NULL,
corrected jsonb NOT NULL,
reason_code text NOT NULL,
appeal_id uuid,
approved_by uuid NOT NULL,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_result_correction_result_id ON assess.result_correction (result_id);
CREATE INDEX ix_result_correction_approved_by ON assess.result_correction (approved_by);
-- A student's accommodation record.
CREATE TABLE assess.accommodation (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
student_id uuid NOT NULL,
kind text NOT NULL
CHECK (kind IN ('extra_time', 'rest_breaks', 'reader', 'scribe', 'large_font', 'high_contrast', 'screen_reader', 'separate_venue', 'other')),
value jsonb,
valid_from date NOT NULL,
valid_to date,
evidence_file_id uuid,
status text NOT NULL DEFAULT 'pending'
CHECK (status IN ('pending', 'active', 'expired', 'rejected')),
decided_by uuid,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_accommodation_student_id ON assess.accommodation (student_id);
CREATE INDEX ix_accommodation_evidence_file_id ON assess.accommodation (evidence_file_id);
CREATE INDEX ix_accommodation_decided_by ON assess.accommodation (decided_by);
-- Applied accommodation for a session candidate.
CREATE TABLE assess.accommodation_grant (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
session_candidate_id uuid NOT NULL,
accommodation_id uuid NOT NULL,
effect jsonb NOT NULL,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_accommodation_grant_session_candidate_id ON assess.accommodation_grant (session_candidate_id);
CREATE INDEX ix_accommodation_grant_accommodation_id ON assess.accommodation_grant (accommodation_id);
-- A student appeal.
CREATE TABLE assess.appeal (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
result_id uuid NOT NULL,
student_id uuid NOT NULL,
reason text NOT NULL,
status text NOT NULL DEFAULT 'submitted'
CHECK (status IN ('submitted', 'accepted', 'rejected', 'remarking', 'decision_pending', 'decided', 'closed')),
outcome text
CHECK (outcome IN ('unchanged', 'increased', 'decreased')),
submitted_at timestamptz NOT NULL,
fee_ref text,
decided_by uuid,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_appeal_result_id ON assess.appeal (result_id);
CREATE INDEX ix_appeal_student_id ON assess.appeal (student_id);
CREATE INDEX ix_appeal_decided_by ON assess.appeal (decided_by);
-- History of an appeal.
CREATE TABLE assess.appeal_event (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
appeal_id uuid NOT NULL,
event text NOT NULL,
actor_id uuid,
detail jsonb,
at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_appeal_event_appeal_id ON assess.appeal_event (appeal_id);
-- A suspected misconduct case.
CREATE TABLE assess.integrity_case (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
student_id uuid NOT NULL,
source text NOT NULL
CHECK (source IN ('invigilator', 'similarity', 'anomaly', 'marker', 'report')),
assessment_id uuid,
status text NOT NULL DEFAULT 'open'
CHECK (status IN ('open', 'investigating', 'hearing', 'decided', 'closed')),
evidence_file_ids uuid[],
outcome text,
sanction text,
owner_id uuid NOT NULL,
marks_hold boolean NOT NULL DEFAULT false,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_integrity_case_student_id ON assess.integrity_case (student_id);
CREATE INDEX ix_integrity_case_assessment_id ON assess.integrity_case (assessment_id);
CREATE INDEX ix_integrity_case_owner_id ON assess.integrity_case (owner_id);
-- A similarity report.
CREATE TABLE assess.similarity_report (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
attempt_id uuid,
assignment_ref text,
provider text NOT NULL,
score_pct numeric(5,2),
spans jsonb,
report_file_id uuid,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_similarity_report_attempt_id ON assess.similarity_report (attempt_id);
CREATE INDEX ix_similarity_report_report_file_id ON assess.similarity_report (report_file_id);
-- An anomaly flagged on an attempt.
CREATE TABLE assess.anomaly (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
attempt_id uuid NOT NULL,
rule text NOT NULL,
score numeric(5,4),
reasons jsonb,
reviewed_by uuid,
outcome text
CHECK (outcome IN ('dismissed', 'incident', 'case')),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_anomaly_attempt_id ON assess.anomaly (attempt_id);
CREATE INDEX ix_anomaly_reviewed_by ON assess.anomaly (reviewed_by);
-- Statistics for an item in an assessment.
CREATE TABLE assess.item_stat (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
question_version_id uuid NOT NULL,
assessment_id uuid NOT NULL,
n integer NOT NULL,
facility numeric(4,3),
discrimination numeric(4,3),
omit_rate numeric(4,3),
mean_time_sec integer,
distractors jsonb,
UNIQUE (question_version_id, assessment_id),
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
CREATE INDEX ix_item_stat_question_version_id ON assess.item_stat (question_version_id);
CREATE INDEX ix_item_stat_assessment_id ON assess.item_stat (assessment_id);
-- Statistics for a whole assessment.
CREATE TABLE assess.assessment_stat (
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
assessment_id uuid NOT NULL UNIQUE,
n integer NOT NULL,
mean numeric(5,2),
sd numeric(5,2),
reliability numeric(4,3),
pass_rate numeric(5,2),
distribution jsonb,
created_at timestamptz NOT NULL DEFAULT now(),
created_by uuid,
updated_at timestamptz NOT NULL DEFAULT now(),
updated_by uuid,
row_version integer NOT NULL DEFAULT 1
);
-- Foreign keys are added after all tables exist, so table order does not matter.
ALTER TABLE assess.question_bank ADD CONSTRAINT fk_question_bank_subject_id FOREIGN KEY (subject_id) REFERENCES core.subject(id);
ALTER TABLE assess.question_bank ADD CONSTRAINT fk_question_bank_owner_id FOREIGN KEY (owner_id) REFERENCES core.staff(id);
ALTER TABLE assess.question ADD CONSTRAINT fk_question_bank_id FOREIGN KEY (bank_id) REFERENCES assess.question_bank(id);
ALTER TABLE assess.question ADD CONSTRAINT fk_question_author_id FOREIGN KEY (author_id) REFERENCES core.staff(id);
ALTER TABLE assess.question_version ADD CONSTRAINT fk_question_version_question_id FOREIGN KEY (question_id) REFERENCES assess.question(id);
ALTER TABLE assess.question_version ADD CONSTRAINT fk_question_version_approved_by FOREIGN KEY (approved_by) REFERENCES core.staff(id);
ALTER TABLE assess.question_option ADD CONSTRAINT fk_question_option_version_id FOREIGN KEY (version_id) REFERENCES assess.question_version(id);
ALTER TABLE assess.question_tag ADD CONSTRAINT fk_question_tag_question_id FOREIGN KEY (question_id) REFERENCES assess.question(id);
ALTER TABLE assess.rubric ADD CONSTRAINT fk_rubric_subject_id FOREIGN KEY (subject_id) REFERENCES core.subject(id);
ALTER TABLE assess.rubric_criterion ADD CONSTRAINT fk_rubric_criterion_rubric_id FOREIGN KEY (rubric_id) REFERENCES assess.rubric(id);
ALTER TABLE assess.exemplar ADD CONSTRAINT fk_exemplar_question_version_id FOREIGN KEY (question_version_id) REFERENCES assess.question_version(id);
ALTER TABLE assess.assessment ADD CONSTRAINT fk_assessment_subject_id FOREIGN KEY (subject_id) REFERENCES core.subject(id);
ALTER TABLE assess.assessment ADD CONSTRAINT fk_assessment_period_id FOREIGN KEY (period_id) REFERENCES core.academic_period(id);
ALTER TABLE assess.blueprint ADD CONSTRAINT fk_blueprint_assessment_id FOREIGN KEY (assessment_id) REFERENCES assess.assessment(id);
ALTER TABLE assess.blueprint_rule ADD CONSTRAINT fk_blueprint_rule_blueprint_id FOREIGN KEY (blueprint_id) REFERENCES assess.blueprint(id);
ALTER TABLE assess.paper ADD CONSTRAINT fk_paper_assessment_id FOREIGN KEY (assessment_id) REFERENCES assess.assessment(id);
ALTER TABLE assess.paper_version ADD CONSTRAINT fk_paper_version_paper_id FOREIGN KEY (paper_id) REFERENCES assess.paper(id);
ALTER TABLE assess.paper_version ADD CONSTRAINT fk_paper_version_memo_file_id FOREIGN KEY (memo_file_id) REFERENCES core.file(id);
ALTER TABLE assess.paper_version ADD CONSTRAINT fk_paper_version_approved_by FOREIGN KEY (approved_by) REFERENCES core.staff(id);
ALTER TABLE assess.paper_item ADD CONSTRAINT fk_paper_item_paper_version_id FOREIGN KEY (paper_version_id) REFERENCES assess.paper_version(id);
ALTER TABLE assess.paper_item ADD CONSTRAINT fk_paper_item_question_version_id FOREIGN KEY (question_version_id) REFERENCES assess.question_version(id);
ALTER TABLE assess.moderation_review ADD CONSTRAINT fk_moderation_review_moderator_id FOREIGN KEY (moderator_id) REFERENCES core.staff(id);
ALTER TABLE assess.moderation_review ADD CONSTRAINT fk_moderation_review_report_file_id FOREIGN KEY (report_file_id) REFERENCES core.file(id);
ALTER TABLE assess.moderation_comment ADD CONSTRAINT fk_moderation_comment_review_id FOREIGN KEY (review_id) REFERENCES assess.moderation_review(id);
ALTER TABLE assess.moderation_sample ADD CONSTRAINT fk_moderation_sample_review_id FOREIGN KEY (review_id) REFERENCES assess.moderation_review(id);
ALTER TABLE assess.moderation_sample ADD CONSTRAINT fk_moderation_sample_attempt_id FOREIGN KEY (attempt_id) REFERENCES assess.attempt(id);
ALTER TABLE assess.venue ADD CONSTRAINT fk_venue_campus_id FOREIGN KEY (campus_id) REFERENCES core.campus(id);
ALTER TABLE assess.workstation ADD CONSTRAINT fk_workstation_venue_id FOREIGN KEY (venue_id) REFERENCES assess.venue(id);
ALTER TABLE assess.exam_session ADD CONSTRAINT fk_exam_session_paper_version_id FOREIGN KEY (paper_version_id) REFERENCES assess.paper_version(id);
ALTER TABLE assess.exam_session ADD CONSTRAINT fk_exam_session_assessment_id FOREIGN KEY (assessment_id) REFERENCES assess.assessment(id);
ALTER TABLE assess.exam_session ADD CONSTRAINT fk_exam_session_venue_id FOREIGN KEY (venue_id) REFERENCES assess.venue(id);
ALTER TABLE assess.session_candidate ADD CONSTRAINT fk_session_candidate_session_id FOREIGN KEY (session_id) REFERENCES assess.exam_session(id);
ALTER TABLE assess.session_candidate ADD CONSTRAINT fk_session_candidate_student_id FOREIGN KEY (student_id) REFERENCES core.student(id);
ALTER TABLE assess.invigilator_assignment ADD CONSTRAINT fk_invigilator_assignment_session_id FOREIGN KEY (session_id) REFERENCES assess.exam_session(id);
ALTER TABLE assess.invigilator_assignment ADD CONSTRAINT fk_invigilator_assignment_staff_id FOREIGN KEY (staff_id) REFERENCES core.staff(id);
ALTER TABLE assess.attempt ADD CONSTRAINT fk_attempt_session_candidate_id FOREIGN KEY (session_candidate_id) REFERENCES assess.session_candidate(id);
ALTER TABLE assess.response ADD CONSTRAINT fk_response_attempt_id FOREIGN KEY (attempt_id) REFERENCES assess.attempt(id);
ALTER TABLE assess.response ADD CONSTRAINT fk_response_paper_item_id FOREIGN KEY (paper_item_id) REFERENCES assess.paper_item(id);
ALTER TABLE assess.attempt_event ADD CONSTRAINT fk_attempt_event_attempt_id FOREIGN KEY (attempt_id) REFERENCES assess.attempt(id);
ALTER TABLE assess.attendance ADD CONSTRAINT fk_attendance_session_candidate_id FOREIGN KEY (session_candidate_id) REFERENCES assess.session_candidate(id);
ALTER TABLE assess.attendance ADD CONSTRAINT fk_attendance_recorded_by FOREIGN KEY (recorded_by) REFERENCES core.staff(id);
ALTER TABLE assess.exam_incident ADD CONSTRAINT fk_exam_incident_session_id FOREIGN KEY (session_id) REFERENCES assess.exam_session(id);
ALTER TABLE assess.exam_incident ADD CONSTRAINT fk_exam_incident_session_candidate_id FOREIGN KEY (session_candidate_id) REFERENCES assess.session_candidate(id);
ALTER TABLE assess.exam_incident ADD CONSTRAINT fk_exam_incident_recorded_by FOREIGN KEY (recorded_by) REFERENCES core.staff(id);
ALTER TABLE assess.marking_batch ADD CONSTRAINT fk_marking_batch_assessment_id FOREIGN KEY (assessment_id) REFERENCES assess.assessment(id);
ALTER TABLE assess.marking_assignment ADD CONSTRAINT fk_marking_assignment_batch_id FOREIGN KEY (batch_id) REFERENCES assess.marking_batch(id);
ALTER TABLE assess.marking_assignment ADD CONSTRAINT fk_marking_assignment_marker_id FOREIGN KEY (marker_id) REFERENCES core.staff(id);
ALTER TABLE assess.marking_assignment ADD CONSTRAINT fk_marking_assignment_attempt_id FOREIGN KEY (attempt_id) REFERENCES assess.attempt(id);
ALTER TABLE assess.mark ADD CONSTRAINT fk_mark_attempt_id FOREIGN KEY (attempt_id) REFERENCES assess.attempt(id);
ALTER TABLE assess.mark ADD CONSTRAINT fk_mark_paper_item_id FOREIGN KEY (paper_item_id) REFERENCES assess.paper_item(id);
ALTER TABLE assess.mark ADD CONSTRAINT fk_mark_marker_id FOREIGN KEY (marker_id) REFERENCES core.staff(id);
ALTER TABLE assess.mark ADD CONSTRAINT fk_mark_supersedes_id FOREIGN KEY (supersedes_id) REFERENCES assess.mark(id);
ALTER TABLE assess.rubric_score ADD CONSTRAINT fk_rubric_score_mark_id FOREIGN KEY (mark_id) REFERENCES assess.mark(id);
ALTER TABLE assess.rubric_score ADD CONSTRAINT fk_rubric_score_criterion_id FOREIGN KEY (criterion_id) REFERENCES assess.rubric_criterion(id);
ALTER TABLE assess.discrepancy ADD CONSTRAINT fk_discrepancy_attempt_id FOREIGN KEY (attempt_id) REFERENCES assess.attempt(id);
ALTER TABLE assess.discrepancy ADD CONSTRAINT fk_discrepancy_paper_item_id FOREIGN KEY (paper_item_id) REFERENCES assess.paper_item(id);
ALTER TABLE assess.discrepancy ADD CONSTRAINT fk_discrepancy_resolved_by FOREIGN KEY (resolved_by) REFERENCES core.staff(id);
ALTER TABLE assess.result ADD CONSTRAINT fk_result_assessment_id FOREIGN KEY (assessment_id) REFERENCES assess.assessment(id);
ALTER TABLE assess.result ADD CONSTRAINT fk_result_student_id FOREIGN KEY (student_id) REFERENCES core.student(id);
ALTER TABLE assess.result ADD CONSTRAINT fk_result_attempt_id FOREIGN KEY (attempt_id) REFERENCES assess.attempt(id);
ALTER TABLE assess.result ADD CONSTRAINT fk_result_approved_by FOREIGN KEY (approved_by) REFERENCES core.staff(id);
ALTER TABLE assess.result_batch ADD CONSTRAINT fk_result_batch_assessment_id FOREIGN KEY (assessment_id) REFERENCES assess.assessment(id);
ALTER TABLE assess.result_batch ADD CONSTRAINT fk_result_batch_approved_by_hod FOREIGN KEY (approved_by_hod) REFERENCES core.staff(id);
ALTER TABLE assess.result_batch ADD CONSTRAINT fk_result_batch_approved_by_exo FOREIGN KEY (approved_by_exo) REFERENCES core.staff(id);
ALTER TABLE assess.sis_export ADD CONSTRAINT fk_sis_export_result_batch_id FOREIGN KEY (result_batch_id) REFERENCES assess.result_batch(id);
ALTER TABLE assess.sis_export ADD CONSTRAINT fk_sis_export_file_id FOREIGN KEY (file_id) REFERENCES core.file(id);
ALTER TABLE assess.result_correction ADD CONSTRAINT fk_result_correction_result_id FOREIGN KEY (result_id) REFERENCES assess.result(id);
ALTER TABLE assess.result_correction ADD CONSTRAINT fk_result_correction_approved_by FOREIGN KEY (approved_by) REFERENCES core.staff(id);
ALTER TABLE assess.accommodation ADD CONSTRAINT fk_accommodation_student_id FOREIGN KEY (student_id) REFERENCES core.student(id);
ALTER TABLE assess.accommodation ADD CONSTRAINT fk_accommodation_evidence_file_id FOREIGN KEY (evidence_file_id) REFERENCES core.file(id);
ALTER TABLE assess.accommodation ADD CONSTRAINT fk_accommodation_decided_by FOREIGN KEY (decided_by) REFERENCES core.staff(id);
ALTER TABLE assess.accommodation_grant ADD CONSTRAINT fk_accommodation_grant_session_candidate_id FOREIGN KEY (session_candidate_id) REFERENCES assess.session_candidate(id);
ALTER TABLE assess.accommodation_grant ADD CONSTRAINT fk_accommodation_grant_accommodation_id FOREIGN KEY (accommodation_id) REFERENCES assess.accommodation(id);
ALTER TABLE assess.appeal ADD CONSTRAINT fk_appeal_result_id FOREIGN KEY (result_id) REFERENCES assess.result(id);
ALTER TABLE assess.appeal ADD CONSTRAINT fk_appeal_student_id FOREIGN KEY (student_id) REFERENCES core.student(id);
ALTER TABLE assess.appeal ADD CONSTRAINT fk_appeal_decided_by FOREIGN KEY (decided_by) REFERENCES core.staff(id);
ALTER TABLE assess.appeal_event ADD CONSTRAINT fk_appeal_event_appeal_id FOREIGN KEY (appeal_id) REFERENCES assess.appeal(id);
ALTER TABLE assess.integrity_case ADD CONSTRAINT fk_integrity_case_student_id FOREIGN KEY (student_id) REFERENCES core.student(id);
ALTER TABLE assess.integrity_case ADD CONSTRAINT fk_integrity_case_assessment_id FOREIGN KEY (assessment_id) REFERENCES assess.assessment(id);
ALTER TABLE assess.integrity_case ADD CONSTRAINT fk_integrity_case_owner_id FOREIGN KEY (owner_id) REFERENCES core.staff(id);
ALTER TABLE assess.similarity_report ADD CONSTRAINT fk_similarity_report_attempt_id FOREIGN KEY (attempt_id) REFERENCES assess.attempt(id);
ALTER TABLE assess.similarity_report ADD CONSTRAINT fk_similarity_report_report_file_id FOREIGN KEY (report_file_id) REFERENCES core.file(id);
ALTER TABLE assess.anomaly ADD CONSTRAINT fk_anomaly_attempt_id FOREIGN KEY (attempt_id) REFERENCES assess.attempt(id);
ALTER TABLE assess.anomaly ADD CONSTRAINT fk_anomaly_reviewed_by FOREIGN KEY (reviewed_by) REFERENCES core.staff(id);
ALTER TABLE assess.item_stat ADD CONSTRAINT fk_item_stat_question_version_id FOREIGN KEY (question_version_id) REFERENCES assess.question_version(id);
ALTER TABLE assess.item_stat ADD CONSTRAINT fk_item_stat_assessment_id FOREIGN KEY (assessment_id) REFERENCES assess.assessment(id);
ALTER TABLE assess.assessment_stat ADD CONSTRAINT fk_assessment_stat_assessment_id FOREIGN KEY (assessment_id) REFERENCES assess.assessment(id);
