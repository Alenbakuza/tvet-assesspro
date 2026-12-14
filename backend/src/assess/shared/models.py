"""SQLAlchemy models for the `assess` schema.

Generated from the migrated database with sqlacodegen and post-processed by gen_models_post.py
(`make models`). Constraints and indexes live in the migrations, which are the source of truth, so the
models carry columns only. Optimistic locking (section 8.2) uses row_version as the version column.
Do not edit by hand: change the migration, migrate, and regenerate.
"""
from __future__ import annotations

import datetime
import decimal
import uuid
from typing import Any, Optional

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Integer, LargeBinary, Numeric, SmallInteger, Text, Time, Uuid, text
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from assess.shared.db import Base
from assess.shared.ids import new_id

class ExamIncident(Base):
    __tablename__ = 'exam_incident'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    session_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    recorded_by: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    session_candidate_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    evidence_file_ids: Mapped[Optional[list[uuid.UUID]]] = mapped_column(ARRAY(Uuid()))
    escalated_case_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class GradeScale(Base):
    __tablename__ = 'grade_scale'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    effective_from: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    boundaries: Mapped[Any] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    pass_pct: Mapped[decimal.Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text('50'))
    pass_symbols: Mapped[Optional[list[str]]] = mapped_column(ARRAY(Text()))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class IdempotencyKey(Base):
    __tablename__ = 'idempotency_key'
    __table_args__ = {'schema': 'assess'}

    principal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    endpoint: Mapped[str] = mapped_column(Text, primary_key=True)
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    request_hash: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    response_body: Mapped[Optional[Any]] = mapped_column(JSONB)
    status_code: Mapped[Optional[int]] = mapped_column(Integer)


class InboxEvent(Base):
    __tablename__ = 'inbox_event'
    __table_args__ = {'schema': 'assess'}

    consumer: Mapped[str] = mapped_column(Text, primary_key=True)
    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    processed_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))


class IntegrityCase(Base):
    __tablename__ = 'integrity_case'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'open'::text"))
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    marks_hold: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    statements: Mapped[Any] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    assessment_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    evidence_file_ids: Mapped[Optional[list[uuid.UUID]]] = mapped_column(ARRAY(Uuid()))
    outcome: Mapped[Optional[str]] = mapped_column(Text)
    sanction: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    reference: Mapped[Optional[str]] = mapped_column(Text)
    title: Mapped[Optional[str]] = mapped_column(Text)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    attempt_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    incident_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    hearing_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    decided_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class OutboxEvent(Base):
    __tablename__ = 'outbox_event'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    source: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'/assess'::text"))
    type: Mapped[str] = mapped_column(Text, nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    dataschema: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[Any] = mapped_column(JSONB, nullable=False)
    time: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('0'))
    correlation_id: Mapped[Optional[str]] = mapped_column(Text)
    traceparent: Mapped[Optional[str]] = mapped_column(Text)
    published_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    last_error: Mapped[Optional[str]] = mapped_column(Text)


class SebConfig(Base):
    __tablename__ = 'seb_config'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    config_hash: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    browser_exam_key: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    settings: Mapped[Any] = mapped_column(JSONB, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class ExamCalendar(Base):
    __tablename__ = 'exam_calendar'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    starts_on: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    period_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class ModerationReview(Base):
    __tablename__ = 'moderation_review'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    moderator_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    is_external: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'assigned'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    decision: Mapped[Optional[str]] = mapped_column(Text)
    report_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    completed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    checklist_code: Mapped[Optional[str]] = mapped_column(Text)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    due_on: Mapped[Optional[datetime.date]] = mapped_column(Date)
    seed: Mapped[Optional[int]] = mapped_column(BigInteger)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Venue(Base):
    __tablename__ = 'venue'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    campus_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    capacity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    accessible: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    layout_cols: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text('6'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Accommodation(Base):
    __tablename__ = 'accommodation'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    valid_from: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    source: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'officer'::text"))
    value: Mapped[Optional[Any]] = mapped_column(JSONB)
    valid_to: Mapped[Optional[datetime.date]] = mapped_column(Date)
    evidence_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    decided_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    decision_reason: Mapped[Optional[str]] = mapped_column(Text)
    decided_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Assessment(Base):
    __tablename__ = 'assessment'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    subject_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    period_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    delivery: Mapped[str] = mapped_column(Text, nullable=False)
    weight_pct: Mapped[decimal.Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    total_marks: Mapped[decimal.Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    ai_suggestions_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'planned'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    config: Mapped[Any] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    is_supplementary: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    duration_min: Mapped[Optional[int]] = mapped_column(Integer)
    pass_mark_pct: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(5, 2))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    exam_on: Mapped[Optional[datetime.date]] = mapped_column(Date)
    grade_scale_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class ModerationComment(Base):
    __tablename__ = 'moderation_comment'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    review_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    item_ref: Mapped[Optional[str]] = mapped_column(Text)
    check_code: Mapped[Optional[str]] = mapped_column(Text)
    answer: Mapped[Optional[str]] = mapped_column(Text)
    comment: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class PracticeTest(Base):
    __tablename__ = 'practice_test'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    question_version_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid()), nullable=False)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('20'))
    permitted_tools: Mapped[list[str]] = mapped_column(ARRAY(Text()), nullable=False, server_default=text("'{calculator_basic}'::text[]"))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    subject_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)


class QuestionBank(Base):
    __tablename__ = 'question_bank'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    subject_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    visibility: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'department'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Rubric(Base):
    __tablename__ = 'rubric'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    max_marks: Mapped[decimal.Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    subject_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Workstation(Base):
    __tablename__ = 'workstation'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    venue_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    seat_no: Mapped[Optional[int]] = mapped_column(SmallInteger)
    last_readiness_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    readiness: Mapped[Optional[Any]] = mapped_column(JSONB)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class AssessmentStat(Base):
    __tablename__ = 'assessment_stat'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    assessment_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    n: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    mean: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(5, 2))
    sd: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(5, 2))
    reliability: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(4, 3))
    pass_rate: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(5, 2))
    distribution: Mapped[Optional[Any]] = mapped_column(JSONB)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Blueprint(Base):
    __tablename__ = 'blueprint'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    assessment_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    tolerance_pct: Mapped[decimal.Decimal] = mapped_column(Numeric(4, 2), nullable=False, server_default=text('2'))
    exclusion_years: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text('2'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class MarkingBatch(Base):
    __tablename__ = 'marking_batch'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    assessment_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    scope: Mapped[Any] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'created'::text"))
    second_marking_pct: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text('10'))
    discrepancy_threshold: Mapped[decimal.Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    name: Mapped[Optional[str]] = mapped_column(Text)
    seed: Mapped[Optional[int]] = mapped_column(BigInteger)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Paper(Base):
    __tablename__ = 'paper'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    assessment_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    form_code: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'A'::text"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    current_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    title: Mapped[Optional[str]] = mapped_column(Text)
    tolerance_reason: Mapped[Optional[str]] = mapped_column(Text)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class PracticeResult(Base):
    __tablename__ = 'practice_result'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    practice_test_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    client_ref: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    score: Mapped[decimal.Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    max_score: Mapped[decimal.Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    completed_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)


class QuestionSet(Base):
    __tablename__ = 'question_set'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    bank_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    stimulus_html: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class ResultBatch(Base):
    __tablename__ = 'result_batch'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    assessment_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    counts: Mapped[Any] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'::text"))
    approved_by_hod: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    approved_by_exo: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    released_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    approved_hod_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    approved_exo_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class RubricCriterion(Base):
    __tablename__ = 'rubric_criterion'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    rubric_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    criterion: Mapped[str] = mapped_column(Text, nullable=False)
    levels: Mapped[Any] = mapped_column(JSONB, nullable=False)
    weight: Mapped[decimal.Decimal] = mapped_column(Numeric(4, 2), nullable=False, server_default=text('1'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class BlueprintRule(Base):
    __tablename__ = 'blueprint_rule'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    blueprint_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    dimension: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    target_marks: Mapped[decimal.Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class PaperVersion(Base):
    __tablename__ = 'paper_version'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    paper_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    exceptions: Mapped[Any] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    memo_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    memo_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    instructions_html: Mapped[Optional[str]] = mapped_column(Text)
    permitted_tools: Mapped[Optional[list[str]]] = mapped_column(ARRAY(Text()))
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    approved_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    coverage: Mapped[Optional[Any]] = mapped_column(JSONB)
    superseded_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Question(Base):
    __tablename__ = 'question'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    bank_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    item_type: Mapped[str] = mapped_column(Text, nullable=False)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    cognitive_level: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'::text"))
    author_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    outcome_code: Mapped[Optional[str]] = mapped_column(Text)
    current_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    set_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    set_position: Mapped[Optional[int]] = mapped_column(SmallInteger)
    review_flag: Mapped[Optional[str]] = mapped_column(Text)
    reviewer_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class ExamSession(Base):
    __tablename__ = 'exam_session'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    assessment_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    venue_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    starts_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'scheduled'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    paused_total_sec: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('0'))
    extension_min: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('0'))
    is_practice: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    paper_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    started_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    key_released_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    package_object: Mapped[Optional[str]] = mapped_column(Text)
    package_sha256: Mapped[Optional[bytes]] = mapped_column(LargeBinary)
    seb_config_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    name: Mapped[Optional[str]] = mapped_column(Text)
    wrapped_key: Mapped[Optional[bytes]] = mapped_column(LargeBinary)
    package_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    paused_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    closed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class PaperApproval(Base):
    __tablename__ = 'paper_approval'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    paper_version_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    stage: Mapped[str] = mapped_column(Text, nullable=False)
    decided_by: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    decided_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    comment: Mapped[Optional[str]] = mapped_column(Text)


class QuestionTag(Base):
    __tablename__ = 'question_tag'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    question_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    tag: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class QuestionVersion(Base):
    __tablename__ = 'question_version'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    question_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    stem_html: Mapped[str] = mapped_column(Text, nullable=False)
    marks: Mapped[decimal.Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'en'::text"))
    provenance: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'human'::text"))
    content_hash: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    shuffle_options: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    keywords: Mapped[list[str]] = mapped_column(ARRAY(Text()), nullable=False, server_default=text("'{}'::text[]"))
    media: Mapped[Any] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    plain_text: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''::text"))
    difficulty_est: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(3, 2))
    time_est_sec: Mapped[Optional[int]] = mapped_column(Integer)
    key: Mapped[Optional[Any]] = mapped_column(JSONB)
    explanation: Mapped[Optional[str]] = mapped_column(Text)
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    approved_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    rubric_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    ai_confirmed_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    ai_meta: Mapped[Optional[Any]] = mapped_column(JSONB)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Exemplar(Base):
    __tablename__ = 'exemplar'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    question_version_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    level_label: Mapped[str] = mapped_column(Text, nullable=False)
    answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    rationale: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class InvigilatorAssignment(Base):
    __tablename__ = 'invigilator_assignment'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    session_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    staff_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'invigilator'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class ItemReview(Base):
    __tablename__ = 'item_review'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    question_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    version_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    reviewer_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    stage: Mapped[str] = mapped_column(Text, nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    comment: Mapped[Optional[str]] = mapped_column(Text)


class ItemStat(Base):
    __tablename__ = 'item_stat'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    question_version_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    assessment_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    n: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    facility: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(4, 3))
    discrimination: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(4, 3))
    omit_rate: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(4, 3))
    mean_time_sec: Mapped[Optional[int]] = mapped_column(Integer)
    distractors: Mapped[Optional[Any]] = mapped_column(JSONB)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class PaperItem(Base):
    __tablename__ = 'paper_item'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    paper_version_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    question_version_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    marks: Mapped[decimal.Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    locked: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    section: Mapped[Optional[str]] = mapped_column(Text)
    shuffle_group: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    set_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class QuestionOption(Base):
    __tablename__ = 'question_option'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    version_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    body_html: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    fixed_position: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    label: Mapped[Optional[str]] = mapped_column(Text)
    feedback: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class SessionCandidate(Base):
    __tablename__ = 'session_candidate'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    session_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    candidate_code: Mapped[str] = mapped_column(Text, nullable=False)
    extra_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text('0'))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'entered'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    entry_source: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'sis'::text"))
    seat_no: Mapped[Optional[int]] = mapped_column(SmallInteger)
    token_hash: Mapped[Optional[bytes]] = mapped_column(LargeBinary)
    token_issued_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    form_code: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    token_expires_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    token_used_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    workstation_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    offline_authorised_until: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class SessionEvent(Base):
    __tablename__ = 'session_event'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    session_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    reason: Mapped[Optional[str]] = mapped_column(Text)
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    detail: Mapped[Optional[Any]] = mapped_column(JSONB)


class AccommodationGrant(Base):
    __tablename__ = 'accommodation_grant'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    session_candidate_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    accommodation_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    effect: Mapped[Any] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Attempt(Base):
    __tablename__ = 'attempt'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    session_candidate_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'not_started'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    individual_extra_min: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('0'))
    interruptions: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('0'))
    started_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    ends_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    submitted_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    receipt_ref: Mapped[Optional[str]] = mapped_column(Text)
    form_code: Mapped[Optional[str]] = mapped_column(Text)
    item_order: Mapped[Optional[Any]] = mapped_column(JSONB)
    randomisation_seed: Mapped[Optional[int]] = mapped_column(BigInteger)
    client_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    last_seen_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    locked_reason: Mapped[Optional[str]] = mapped_column(Text)
    hand_raised_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    offline_since: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    submit_kind: Mapped[Optional[str]] = mapped_column(Text)
    option_orders: Mapped[Optional[Any]] = mapped_column(JSONB)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Attendance(Base):
    __tablename__ = 'attendance'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    session_candidate_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    identity_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    arrived_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    method: Mapped[Optional[str]] = mapped_column(Text)
    recorded_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    note: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Anomaly(Base):
    __tablename__ = 'anomaly'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    attempt_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    rule: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    score: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(5, 4))
    reasons: Mapped[Optional[Any]] = mapped_column(JSONB)
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    outcome: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    reviewed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    session_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class AttemptEvent(Base):
    __tablename__ = 'attempt_event'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    attempt_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    event: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    detail: Mapped[Optional[Any]] = mapped_column(JSONB)


class Discrepancy(Base):
    __tablename__ = 'discrepancy'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    attempt_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    first_mark: Mapped[decimal.Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    second_mark: Mapped[decimal.Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'open'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    paper_item_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    resolved_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    final_mark: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(7, 2))
    resolution_note: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class ModerationSample(Base):
    __tablename__ = 'moderation_sample'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    review_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    attempt_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    seed: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    moderator_mark: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(7, 2))
    difference: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(7, 2))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class MonitorAlert(Base):
    __tablename__ = 'monitor_alert'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    session_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    raised_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    attempt_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    detail: Mapped[Optional[Any]] = mapped_column(JSONB)
    acknowledged_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    acknowledged_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))


class Response(Base):
    __tablename__ = 'response'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    attempt_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    paper_item_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    saved_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    answer: Mapped[Optional[Any]] = mapped_column(JSONB)
    answer_text: Mapped[Optional[str]] = mapped_column(Text)
    time_spent_sec: Mapped[Optional[int]] = mapped_column(Integer)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Result(Base):
    __tablename__ = 'result'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    assessment_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    attempt_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    raw_marks: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(7, 2))
    percentage: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(5, 2))
    symbol: Mapped[Optional[str]] = mapped_column(Text)
    hold_reason: Mapped[Optional[str]] = mapped_column(Text)
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    released_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    components: Mapped[Optional[Any]] = mapped_column(JSONB)
    result_batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class SimilarityReport(Base):
    __tablename__ = 'similarity_report'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'open'::text"))
    attempt_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    assignment_ref: Mapped[Optional[str]] = mapped_column(Text)
    score_pct: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(5, 2))
    spans: Mapped[Optional[Any]] = mapped_column(JSONB)
    report_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    other_attempt_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    paper_item_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    assessment_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class Appeal(Base):
    __tablename__ = 'appeal'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    result_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'submitted'::text"))
    submitted_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    kind: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'appeal'::text"))
    evidence_file_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid()), nullable=False, server_default=text("'{}'::uuid[]"))
    outcome: Mapped[Optional[str]] = mapped_column(Text)
    fee_ref: Mapped[Optional[str]] = mapped_column(Text)
    decided_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    reference: Mapped[Optional[str]] = mapped_column(Text)
    decided_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    decision_note: Mapped[Optional[str]] = mapped_column(Text)
    previous_marks: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(7, 2))
    remark_marks: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(7, 2))
    final_marks: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(7, 2))

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class ResultCorrection(Base):
    __tablename__ = 'result_correction'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    result_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    previous: Mapped[Any] = mapped_column(JSONB, nullable=False)
    corrected: Mapped[Any] = mapped_column(JSONB, nullable=False)
    reason_code: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'::text"))
    appeal_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    requested_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    note: Mapped[Optional[str]] = mapped_column(Text)
    approved_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class AppealEvent(Base):
    __tablename__ = 'appeal_event'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    appeal_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    event: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    detail: Mapped[Optional[Any]] = mapped_column(JSONB)


class Mark(Base):
    __tablename__ = 'mark'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    attempt_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    marks: Mapped[decimal.Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    entered_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    flags: Mapped[list[str]] = mapped_column(ARRAY(Text()), nullable=False, server_default=text("'{}'::text[]"))
    paper_item_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    marker_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    rubric_levels: Mapped[Optional[Any]] = mapped_column(JSONB)
    comment: Mapped[Optional[str]] = mapped_column(Text)
    reason_code: Mapped[Optional[str]] = mapped_column(Text)
    supersedes_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    ai_suggestion: Mapped[Optional[Any]] = mapped_column(JSONB)
    appeal_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)


class MarkingAssignment(Base):
    __tablename__ = 'marking_assignment'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    marker_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    attempt_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'assigned'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    seconds_spent: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('0'))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    started_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    completed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    appeal_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class SisExport(Base):
    __tablename__ = 'sis_export'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    kind: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'results'::text"))
    acknowledged_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('0'))
    exceptions: Mapped[Any] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('0'))
    result_batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    file_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    sent_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    ack_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    error: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    payload: Mapped[Optional[Any]] = mapped_column(JSONB)
    result_correction_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    __mapper_args__ = {'version_id_col': row_version, 'eager_defaults': True}


class RubricScore(Base):
    __tablename__ = 'rubric_score'
    __table_args__ = {'schema': 'assess'}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    mark_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    criterion_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    level_label: Mapped[str] = mapped_column(Text, nullable=False)
    marks: Mapped[decimal.Decimal] = mapped_column(Numeric(6, 2), nullable=False)

