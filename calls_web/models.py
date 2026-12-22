from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, Column, DateTime, Integer, Text, UniqueConstraint
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    # The legacy application stored naive local datetimes. Keep naive values for parity.
    return datetime.now()


class TimestampMixin(SQLModel):
    # No explicit Column here: SQLModel reuses mixin Column objects between tables.
    created_at: datetime = Field(default_factory=utcnow, nullable=False)
    updated_at: datetime = Field(default_factory=utcnow, nullable=False)


class User(TimestampMixin, table=True):
    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    email: Optional[str] = Field(default=None, index=True)
    username: str = Field(index=True)
    firstname: Optional[str] = None
    lastname: Optional[str] = None
    department: Optional[str] = None
    position: Optional[str] = None
    phone: Optional[str] = None
    dn: Optional[str] = None
    organization: Optional[str] = None
    bitrix_id: Optional[int] = Field(default=None, index=True)
    is_moderator: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
    is_admin: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
    deleted_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime, nullable=True))


class Employee(TimestampMixin, table=True):
    __tablename__ = "employees"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, index=True)
    employee_id: int = Field(index=True)
    status_id: Optional[int] = None
    extension_number: Optional[int] = Field(default=None, index=True)
    login: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    full_name: Optional[str] = Field(default=None, index=True)
    status: Optional[str] = None
    calls_available: bool = Field(default=False, sa_column=Column(Boolean, default=False))
    calls_recording: Optional[bool] = Field(default=None, sa_column=Column(Boolean, nullable=True))
    transcribe: bool = Field(default=False, sa_column=Column(Boolean, default=False))
    allowed_call_types: Optional[list] = Field(default=None, sa_column=Column(JSON))
    in_external_allowed_directions: Optional[list] = Field(default=None, sa_column=Column(JSON))
    in_internal_allowed_directions: Optional[list] = Field(default=None, sa_column=Column(JSON))
    allowed_out_call_types: Optional[list] = Field(default=None, sa_column=Column(JSON))
    out_external_allowed_directions: Optional[list] = Field(default=None, sa_column=Column(JSON))
    out_internal_allowed_directions: Optional[list] = Field(default=None, sa_column=Column(JSON))


class VirtualNumber(TimestampMixin, table=True):
    __tablename__ = "virtual_numbers"

    id: Optional[int] = Field(default=None, primary_key=True)
    virtual_number_id: int = Field(index=True)
    number: str = Field(index=True)
    type: Optional[str] = None
    prefix: Optional[str] = None
    status: Optional[str] = None
    category: Optional[str] = None
    activation_date: Optional[datetime] = None


class Scenario(TimestampMixin, table=True):
    __tablename__ = "scenarios"

    id: Optional[int] = Field(default=None, primary_key=True)
    scenario_id: int = Field(index=True)
    name: Optional[str] = None
    virtual_number_id: Optional[int] = Field(default=None, index=True)


class ScenarioOperation(TimestampMixin, table=True):
    __tablename__ = "scenario_operations"

    id: Optional[int] = Field(default=None, primary_key=True)
    scenario_id: Optional[int] = Field(default=None, index=True)
    operation_id: int = Field(index=True)
    name: Optional[str] = None
    b24_created_by: Optional[int] = None
    b24_responsible_id: Optional[int] = None


class Status(TimestampMixin, table=True):
    __tablename__ = "statuses"

    id: Optional[int] = Field(default=None, primary_key=True)
    status_id: int = Field(index=True)
    name: Optional[str] = None
    description: Optional[str] = None
    color: Optional[str] = None
    priority: Optional[int] = None
    mnemonic: Optional[str] = None
    is_deleted: bool = Field(default=False, sa_column=Column(Boolean, default=False))
    allowed_phone_protocols: Optional[list] = Field(default=None, sa_column=Column(JSON))


class Group(TimestampMixin, table=True):
    __tablename__ = "groups"

    id: Optional[int] = Field(default=None, primary_key=True)
    group_id: int = Field(index=True)
    name: Optional[str] = None


class EmployeeGroup(TimestampMixin, table=True):
    __tablename__ = "employee_groups"

    id: Optional[int] = Field(default=None, primary_key=True)
    employee_id: int = Field(index=True)
    group_id: int = Field(index=True)


class Search(TimestampMixin, table=True):
    __tablename__ = "searches"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    name: str
    description: Optional[str] = None
    employees: Optional[list] = Field(default=None, sa_column=Column(JSON))
    departments: Optional[list] = Field(default=None, sa_column=Column(JSON))
    numbers: Optional[list] = Field(default=None, sa_column=Column(JSON))
    scenarios: Optional[list] = Field(default=None, sa_column=Column(JSON))
    operations: Optional[list] = Field(default=None, sa_column=Column(JSON))
    options: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    direction: Optional[str] = None
    is_internal: Optional[bool] = Field(default=None, sa_column=Column(Boolean, nullable=True))
    call_status: Optional[str] = None
    only_recorded: Optional[bool] = Field(default=None, sa_column=Column(Boolean, nullable=True))
    notifications: bool = Field(default=False, sa_column=Column(Boolean, default=False))


class UserDashboard(TimestampMixin, table=True):
    __tablename__ = "user_dashboards"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    name: Optional[str] = None
    default: bool = Field(default=False, sa_column=Column(Boolean, default=False))
    order: int = Field(default=0)


class DashboardPanel(TimestampMixin, table=True):
    __tablename__ = "dashboard_panels"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    dashboard_id: int = Field(index=True)
    search_id: Optional[int] = Field(default=None, index=True)
    name: Optional[str] = None
    order: int = Field(default=0)
    options: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    filter: Optional[dict] = Field(default=None, sa_column=Column(JSON))


class AnalyticsDashboard(TimestampMixin, table=True):
    __tablename__ = "analytics_dashboards"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    name: str
    order: int = Field(default=0)
    is_default: bool = Field(default=False, sa_column=Column(Boolean, default=False))


class AnalyticsWidget(TimestampMixin, table=True):
    __tablename__ = "analytics_widgets"

    id: Optional[int] = Field(default=None, primary_key=True)
    dashboard_id: int = Field(index=True)
    user_id: int = Field(index=True)
    search_id: int = Field(index=True)
    widget_type: str
    title: Optional[str] = None
    period_preset: str = Field(default="day")
    period_days: int = Field(default=1)
    bucket: Optional[str] = None
    options: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    order: int = Field(default=0)
    cols: int = Field(default=6)
    rows: int = Field(default=9)


class Call(TimestampMixin, table=True):
    __tablename__ = "calls"

    id: Optional[int] = Field(default=None, primary_key=True)
    call_session_id: int = Field(sa_column=Column(Integer, unique=True, index=True, nullable=False))
    scenario_id: Optional[int] = Field(default=None, index=True)
    virtual_phone_number_id: Optional[int] = Field(default=None, index=True)
    direction: str = Field(index=True)
    employee_id: Optional[int] = Field(default=None, index=True)
    is_internal: bool = Field(default=False, sa_column=Column(Boolean, default=False))
    call_source: Optional[str] = None
    call_status: Optional[str] = Field(default=None, index=True)
    extension_phone_number: Optional[str] = None
    contact_phone_number: str = Field(index=True)
    start_time: datetime = Field(sa_column=Column(DateTime, nullable=False, index=True))
    answer_time: Optional[datetime] = None
    finish_time: Optional[datetime] = None
    finish_reason: Optional[str] = Field(default=None, index=True)
    talk_time_duration: Optional[int] = None
    total_time_duration: Optional[int] = None
    wait_time_duration: Optional[int] = None
    call_record_file: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    call_record_duration: Optional[int] = None
    last_scenario_operation_id: Optional[int] = Field(default=None, index=True)
    last_scenario_operation_name: Optional[str] = None
    is_unique: bool = Field(default=False, sa_column=Column("unique", Boolean, default=False))
    related_call_id: Optional[int] = Field(default=None, index=True)
    group_ids: Optional[list] = Field(default=None, sa_column=Column(JSON))
    employee_ids: Optional[list] = Field(default=None, sa_column=Column(JSON))
    checked: bool = Field(default=False, sa_column=Column(Boolean, default=False))
    speech_id: Optional[int] = Field(default=None, index=True)
    tags: Optional[list] = Field(default=None, sa_column=Column(JSON))
    analyze_finished: bool = Field(default=False, sa_column=Column(Boolean, default=False))
    operator_problem_score: Optional[int] = None
    client_problem_score: Optional[int] = None
    is_problem: bool = Field(default=False, sa_column=Column(Boolean, default=False))
    conversation: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    comment: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))


class WebhookEvent(SQLModel, table=True):
    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint("call_session_id", "event_type", name="uq_webhook_event"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    call_session_id: int = Field(index=True)
    event_type: str = Field(index=True)
    payload: dict = Field(sa_column=Column(JSON, nullable=False))
    received_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime, nullable=False))
    processed_at: Optional[datetime] = None
    error: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))


class WebhookSubscription(TimestampMixin, table=True):
    __tablename__ = "webhook_subscriptions"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, unique=True)
    url: str = Field(default="")
    events: Optional[list] = Field(default=None, sa_column=Column(JSON))
    is_active: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))


class WebhookDelivery(TimestampMixin, table=True):
    __tablename__ = "webhook_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "subscription_id", "event_type", "call_session_id", name="uq_webhook_delivery"
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    subscription_id: int = Field(index=True)
    user_id: int = Field(index=True)
    event_type: str = Field(index=True)
    call_session_id: int = Field(index=True)
    call_id: Optional[int] = Field(default=None, index=True)
    url: str
    payload: dict = Field(sa_column=Column(JSON, nullable=False))
    status: str = Field(default="pending", index=True)
    attempts: int = Field(default=0)
    max_attempts: int = Field(default=5)
    next_attempt_at: Optional[datetime] = Field(default=None, index=True)
    last_attempt_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    http_status: Optional[int] = None
    last_error: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    response_excerpt: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))


class AppSetting(SQLModel, table=True):
    __tablename__ = "app_settings"

    key: str = Field(primary_key=True)
    value: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    updated_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime, nullable=False))


class ScheduledJob(TimestampMixin, table=True):
    __tablename__ = "scheduled_jobs"

    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)
    title: str
    description: Optional[str] = None
    cron: str
    timezone: str = "Europe/Moscow"
    enabled: bool = Field(default=True, sa_column=Column(Boolean, default=True))
    timeout_seconds: int = 3600
    allow_manual_run: bool = Field(default=True, sa_column=Column(Boolean, default=True))


class JobRun(SQLModel, table=True):
    __tablename__ = "job_runs"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_key: str = Field(index=True)
    trigger: str = "schedule"  # schedule | manual | startup
    status: str = Field(default="running", index=True)  # running | success | failed | interrupted
    started_at: datetime = Field(default_factory=utcnow, index=True)
    finished_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    output: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    error: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    triggered_by_user_id: Optional[int] = None


class Notification(TimestampMixin, table=True):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_notification_dedupe_key"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    channel: str = Field(default="email", index=True)
    event_type: str = Field(index=True)
    recipient: str = Field(index=True)
    user_id: Optional[int] = Field(default=None, index=True)
    subject: str
    body: str = Field(sa_column=Column(Text, nullable=False))
    payload: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    attachments: Optional[list] = Field(default=None, sa_column=Column(JSON))
    status: str = Field(default="pending", index=True)  # pending | sending | sent | failed
    attempts: int = 0
    max_attempts: int = 5
    dedupe_key: Optional[str] = None
    last_error: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    next_attempt_at: Optional[datetime] = Field(default=None, index=True)
    last_attempt_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None


CALLS_TABLES = [
    User.__table__,
    Employee.__table__,
    VirtualNumber.__table__,
    Scenario.__table__,
    ScenarioOperation.__table__,
    Status.__table__,
    Group.__table__,
    EmployeeGroup.__table__,
    Search.__table__,
    UserDashboard.__table__,
    DashboardPanel.__table__,
    AnalyticsDashboard.__table__,
    AnalyticsWidget.__table__,
    Call.__table__,
    WebhookEvent.__table__,
    WebhookSubscription.__table__,
    WebhookDelivery.__table__,
    AppSetting.__table__,
    ScheduledJob.__table__,
    JobRun.__table__,
    Notification.__table__,
]
