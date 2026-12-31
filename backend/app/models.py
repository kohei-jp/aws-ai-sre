"""Incident のデータモデル。

仕様の正は docs/03-data-model.md、コード上の型の正は本ファイルとする (D-9)。
食い違いを見つけたら、どちらかに合わせて直さず、止まって確認する。
"""

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta, timezone
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    model_validator,
)

JST = timezone(timedelta(hours=9), "JST")


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


UtcDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]
# Crockford の Base32 で 26 文字。128 ビットに収めるため、先頭は 7 以下になる。
Ulid = Annotated[str, Field(pattern=r"^[0-7][0-9A-HJKMNP-TV-Z]{25}$")]
EvidenceId = Annotated[str, Field(pattern=r"^EV-[1-9][0-9]*$")]
CauseId = Annotated[str, Field(pattern=r"^C-[1-9][0-9]*$")]
ActionId = Annotated[str, Field(pattern=r"^A-[1-9][0-9]*$")]


class IncidentStatus(StrEnum):
    OPEN = "open"
    MITIGATED = "mitigated"
    RESOLVED = "resolved"


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Scenario(StrEnum):
    ALB_5XX_INCREASE = "alb_5xx_increase"
    OTHER = "other"


class AlarmType(StrEnum):
    METRIC = "metric"
    METRIC_MATH = "metric_math"
    ANOMALY_DETECTION = "anomaly_detection"
    COMPOSITE = "composite"
    LOG = "log"


class TimelineKind(StrEnum):
    CHANGE_DETECTED = "change_detected"
    ALARM_TRIGGERED = "alarm_triggered"
    ALARM_RECOVERED = "alarm_recovered"
    ANALYSIS_STARTED = "analysis_started"
    ANALYSIS_SUCCEEDED = "analysis_succeeded"
    ANALYSIS_FAILED = "analysis_failed"
    STATUS_CHANGED = "status_changed"
    FEEDBACK_ADDED = "feedback_added"


class Actor(StrEnum):
    SYSTEM = "system"
    AI = "ai"
    USER = "user"


class EvidenceType(StrEnum):
    METRIC = "metric"
    LOG = "log"
    CLOUDTRAIL_EVENT = "cloudtrail_event"
    RESOURCE_STATE = "resource_state"


class AnalysisStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    NOT_SUPPORTED = "not_supported"


class Analyzer(StrEnum):
    MOCK = "mock"
    BEDROCK = "bedrock"


class Conclusion(StrEnum):
    IDENTIFIED = "identified"
    INCONCLUSIVE = "inconclusive"


class Likelihood(StrEnum):
    """原因候補の確からしさ。定義の順が、原因候補の並び順になる (D-23)。"""

    LIKELY = "likely"
    POSSIBLE = "possible"
    RULED_OUT = "ruled_out"


class ActionRisk(StrEnum):
    READ_ONLY = "read_only"
    REQUIRES_APPROVAL = "requires_approval"


class Verdict(StrEnum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    UNSURE = "unsure"


class _Model(BaseModel):
    """全モデルの基底。未知のフィールドを受け付けない。"""

    # API は値がないフィールドも null で返す。OpenAPI でも、省略されないことを示す。
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


# アラームの種類ごとに、値が必須のフィールド。ここにないものは null にする (D-22)。
_ALARM_FIELDS = {
    AlarmType.METRIC: {"namespace", "metric_name", "threshold", "comparison"},
    AlarmType.METRIC_MATH: {"expression", "threshold", "comparison"},
    AlarmType.ANOMALY_DETECTION: {"expression", "comparison"},
    AlarmType.COMPOSITE: {"expression"},
    AlarmType.LOG: {"expression", "threshold", "comparison"},
}


class AlarmTrigger(_Model):
    """Incident の起点になったアラーム。"""

    alarm_name: str
    alarm_arn: str
    alarm_type: AlarmType
    namespace: str | None = None
    metric_name: str | None = None
    expression: str | None = None
    threshold: float | None = None
    comparison: str | None = None
    state_changed_at: UtcDatetime
    reason: str
    recovered_at: UtcDatetime | None = None
    fired_count: int = Field(ge=1)
    last_fired_at: UtcDatetime

    @model_validator(mode="after")
    def _check_fields_of_alarm_type(self) -> Self:
        required = _ALARM_FIELDS[self.alarm_type]
        for field in ("namespace", "metric_name", "expression", "threshold", "comparison"):
            has_value = getattr(self, field) is not None
            if field in required and not has_value:
                raise ValueError(f"{field} is required when alarm_type is {self.alarm_type}")
            if field not in required and has_value:
                raise ValueError(f"{field} must be null when alarm_type is {self.alarm_type}")
        return self

    @model_validator(mode="after")
    def _check_last_fired_at(self) -> Self:
        if self.last_fired_at < self.state_changed_at:
            raise ValueError("last_fired_at must not be before state_changed_at")
        return self


class AwsResource(_Model):
    resource_type: str
    resource_id: str
    name: str
    account_id: str
    region: str


class Impact(_Model):
    summary: str
    affected_resources: list[AwsResource]
    started_at: UtcDatetime
    ended_at: UtcDatetime | None = None
    peak_error_rate_percent: float | None = None
    estimated_failed_requests: int | None = None


class InvestigationWindow(_Model):
    """調査で参照した時間の範囲。分析を後から再現するために残す。"""

    start: UtcDatetime
    end: UtcDatetime | None = None


class TimelineEvent(_Model):
    """Incident の出来事。人の操作の記録 (監査ログ) も兼ねる。"""

    at: UtcDatetime
    kind: TimelineKind
    summary: str
    actor: Actor
    # 認証の仕組みが発行する ID を入れる。メールアドレスや氏名は入れない。
    actor_id: str | None = None
    evidence_ids: list[EvidenceId]

    @model_validator(mode="after")
    def _check_actor_id(self) -> Self:
        if self.actor_id is not None and self.actor != Actor.USER:
            raise ValueError(f"actor_id must be null when actor is {self.actor}")
        return self


class _EvidenceBase(_Model):
    id: EvidenceId
    title: str
    summary: str
    source: str
    observed_at: UtcDatetime
    console_url: str | None = None


class MetricDatapoint(_Model):
    timestamp: UtcDatetime
    value: float


class MetricEvidence(_EvidenceBase):
    type: Literal[EvidenceType.METRIC]
    namespace: str
    metric_name: str
    dimensions: dict[str, str]
    stat: str
    unit: str | None = None
    datapoints: list[MetricDatapoint]


class LogLine(_Model):
    timestamp: UtcDatetime
    message: str


class LogEvidence(_EvidenceBase):
    type: Literal[EvidenceType.LOG]
    log_group: str
    query: str | None = None
    lines: list[LogLine]


class CloudTrailEvidence(_EvidenceBase):
    """実行者と対象リソースは、ARN または名前の文字列で持つ (D-26)。"""

    type: Literal[EvidenceType.CLOUDTRAIL_EVENT]
    event_name: str
    event_source: str
    event_id: str
    user_identity: str
    resources: list[str]
    request_parameters: dict[str, JsonValue] | None = None


class ResourceStateEvidence(_EvidenceBase):
    type: Literal[EvidenceType.RESOURCE_STATE]
    resource: AwsResource
    state: dict[str, str]


Evidence = Annotated[
    MetricEvidence | LogEvidence | CloudTrailEvidence | ResourceStateEvidence,
    Field(discriminator="type"),
]


class CauseCandidate(_Model):
    id: CauseId
    title: str
    description: str
    confidence: float = Field(ge=0.0, le=1.0)
    likelihood: Likelihood
    evidence_ids: list[EvidenceId] = Field(min_length=1)


class RecommendedAction(_Model):
    """推奨対応。提案だけを行い、システムは実行しない。"""

    id: ActionId
    title: str
    description: str
    priority: int = Field(ge=1)
    risk: ActionRisk
    related_cause_ids: list[CauseId]


class Analysis(_Model):
    """最新の AI 分析。失敗しても、Incident は対応中のまま扱える。"""

    status: AnalysisStatus
    analyzer: Analyzer
    model_id: str | None = None
    started_at: UtcDatetime | None = None
    finished_at: UtcDatetime | None = None
    conclusion: Conclusion | None = None
    summary: str | None = None
    cause_candidates: list[CauseCandidate]
    recommended_actions: list[RecommendedAction]
    open_questions: list[str]
    error: str | None = None

    @property
    def top_cause(self) -> CauseCandidate | None:
        """否定されていない先頭の原因候補。並び順は検証済みなので、ここでは並べ替えない。"""
        remaining = (c for c in self.cause_candidates if c.likelihood != Likelihood.RULED_OUT)
        return next(remaining, None)

    @model_validator(mode="after")
    def _check_fields_of_status(self) -> Self:
        succeeded = self.status == AnalysisStatus.SUCCEEDED
        failed = self.status == AnalysisStatus.FAILED
        rules = {"conclusion": succeeded, "summary": succeeded, "error": failed}
        for field, expected in rules.items():
            has_value = getattr(self, field) is not None
            if expected and not has_value:
                raise ValueError(f"{field} is required when status is {self.status}")
            if not expected and has_value:
                raise ValueError(f"{field} must be empty when status is {self.status}")
        if self.cause_candidates and not succeeded:
            raise ValueError(f"cause_candidates must be empty when status is {self.status}")
        if self.conclusion == Conclusion.IDENTIFIED and self.top_cause is None:
            raise ValueError("identified requires a cause that is not ruled out")
        return self

    @model_validator(mode="after")
    def _check_causes_and_actions(self) -> Self:
        _check_unique(cause.id for cause in self.cause_candidates)
        _check_unique(action.id for action in self.recommended_actions)
        order = list(Likelihood)
        keys = [(order.index(c.likelihood), -c.confidence) for c in self.cause_candidates]
        if keys != sorted(keys):
            raise ValueError("cause_candidates must be ordered by likelihood, then confidence")
        return self


class CauseVerdict(_Model):
    cause_id: CauseId
    verdict: Verdict
    comment: str | None = None
    judged_at: UtcDatetime


class Feedback(_Model):
    """原因候補に対する人の判定。AI の精度を測るために使う。"""

    cause_verdicts: list[CauseVerdict]
    confirmed_root_cause: str | None = None


class Incident(_Model):
    id: Ulid
    display_id: str
    schema_version: int
    version: int
    title: str
    status: IncidentStatus
    severity: Severity
    scenario: Scenario
    account_id: str
    region: str
    dedup_key: str
    trigger: AlarmTrigger
    impact: Impact
    investigation_window: InvestigationWindow
    timeline: list[TimelineEvent]
    evidence: list[Evidence]
    analysis: Analysis
    feedback: Feedback
    detected_at: UtcDatetime
    created_at: UtcDatetime
    updated_at: UtcDatetime
    resolved_at: UtcDatetime | None = None

    @model_validator(mode="after")
    def _check_display_id(self) -> Self:
        expected = f"INC-{self.detected_at.astimezone(JST):%Y%m%d}-{self.id[-4:]}"
        if self.display_id != expected:
            raise ValueError(f"display_id must be {expected}")
        return self

    @model_validator(mode="after")
    def _check_references(self) -> Self:
        _check_unique(evidence.id for evidence in self.evidence)
        evidence_ids = {evidence.id for evidence in self.evidence}
        cause_ids = {cause.id for cause in self.analysis.cause_candidates}
        for cause in self.analysis.cause_candidates:
            _check_known("evidence", cause.evidence_ids, evidence_ids)
        for event in self.timeline:
            _check_known("evidence", event.evidence_ids, evidence_ids)
        for action in self.analysis.recommended_actions:
            _check_known("cause", action.related_cause_ids, cause_ids)
        _check_known("cause", (v.cause_id for v in self.feedback.cause_verdicts), cause_ids)
        return self

    @model_validator(mode="after")
    def _check_supported_scenario(self) -> Self:
        is_other = self.scenario == Scenario.OTHER
        if is_other != (self.analysis.status == AnalysisStatus.NOT_SUPPORTED):
            raise ValueError("scenario other and analysis status not_supported must go together")
        return self

    @model_validator(mode="after")
    def _check_investigation_window(self) -> Self:
        status = self.analysis.status
        has_end = self.investigation_window.end is not None
        if status in (AnalysisStatus.PENDING, AnalysisStatus.NOT_SUPPORTED) and has_end:
            raise ValueError(f"investigation_window.end must be null when analysis is {status}")
        if status == AnalysisStatus.SUCCEEDED and not has_end:
            raise ValueError("investigation_window.end is required when analysis is succeeded")
        return self


class IncidentSummary(_Model):
    """一覧用の軽い要約。証拠などの大きなデータは含めない。"""

    id: Ulid
    display_id: str
    title: str
    status: IncidentStatus
    severity: Severity
    scenario: Scenario
    analysis_status: AnalysisStatus
    conclusion: Conclusion | None
    top_cause: str | None
    top_cause_likelihood: Likelihood | None
    recovered_at: UtcDatetime | None
    fired_count: int
    last_fired_at: UtcDatetime
    confirmed_root_cause: str | None
    detected_at: UtcDatetime
    updated_at: UtcDatetime

    @classmethod
    def from_incident(cls, incident: Incident) -> Self:
        top_cause = incident.analysis.top_cause
        return cls(
            id=incident.id,
            display_id=incident.display_id,
            title=incident.title,
            status=incident.status,
            severity=incident.severity,
            scenario=incident.scenario,
            analysis_status=incident.analysis.status,
            conclusion=incident.analysis.conclusion,
            top_cause=top_cause.title if top_cause else None,
            top_cause_likelihood=top_cause.likelihood if top_cause else None,
            recovered_at=incident.trigger.recovered_at,
            fired_count=incident.trigger.fired_count,
            last_fired_at=incident.trigger.last_fired_at,
            confirmed_root_cause=incident.feedback.confirmed_root_cause,
            detected_at=incident.detected_at,
            updated_at=incident.updated_at,
        )


def _check_unique(ids: Iterable[str]) -> None:
    seen: set[str] = set()
    for item in ids:
        if item in seen:
            raise ValueError(f"duplicate ID: {item}")
        seen.add(item)


def _check_known(kind: str, ids: Iterable[str], known: set[str]) -> None:
    for item in ids:
        if item not in known:
            raise ValueError(f"unknown {kind} ID: {item}")
