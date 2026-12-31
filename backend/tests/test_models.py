"""docs/03-data-model.md の受け入れ条件のうち、モックデータ以外を確かめる。"""

import re
from typing import Any

import pytest
from pydantic import ValidationError

from app.models import Incident, IncidentSummary
from tests.factories import (
    action_data,
    cause_data,
    evidence_data,
    incident_data,
    incident_with_analysis,
    inconclusive_incident,
    not_supported_incident,
    trigger_data,
)


def dump(data: dict[str, Any]) -> dict[str, Any]:
    return Incident.model_validate(data).model_dump(mode="json")


def assert_valid(data: dict[str, Any]) -> None:
    assert dump(data) == data


def assert_invalid(data: dict[str, Any], message: str) -> None:
    """別の原因のエラーでテストが通らないように、メッセージも確かめる。"""
    with pytest.raises(ValidationError, match=re.escape(message)):
        Incident.model_validate(data)


def summarize(data: dict[str, Any]) -> dict[str, Any]:
    return IncidentSummary.from_incident(Incident.model_validate(data)).model_dump(mode="json")


def test_valid_incident_keeps_every_field() -> None:
    assert_valid(incident_data())


# 参照の整合性


def test_cause_with_unknown_evidence_is_invalid() -> None:
    data = incident_data()
    data["analysis"]["cause_candidates"][0]["evidence_ids"] = ["EV-1", "EV-99"]
    assert_invalid(data, "unknown evidence ID: EV-99")


def test_action_with_unknown_cause_is_invalid() -> None:
    data = incident_data()
    data["analysis"]["recommended_actions"][0]["related_cause_ids"] = ["C-99"]
    assert_invalid(data, "unknown cause ID: C-99")


def test_timeline_with_unknown_evidence_is_invalid() -> None:
    data = incident_data()
    data["timeline"][0]["evidence_ids"] = ["EV-99"]
    assert_invalid(data, "unknown evidence ID: EV-99")


def test_verdict_with_unknown_cause_is_invalid() -> None:
    data = incident_data()
    data["feedback"]["cause_verdicts"][0]["cause_id"] = "C-99"
    assert_invalid(data, "unknown cause ID: C-99")


def test_duplicate_evidence_id_is_invalid() -> None:
    data = incident_data()
    data["evidence"].append(evidence_data("EV-1", "log"))
    assert_invalid(data, "duplicate ID: EV-1")


def test_duplicate_cause_id_is_invalid() -> None:
    data = incident_data()
    data["analysis"]["cause_candidates"].append(cause_data("C-1", "ruled_out", 0.0))
    assert_invalid(data, "duplicate ID: C-1")


def test_duplicate_action_id_is_invalid() -> None:
    data = incident_data()
    data["analysis"]["recommended_actions"].append(action_data("A-1"))
    assert_invalid(data, "duplicate ID: A-1")


# フィールドのルール


def test_cause_without_evidence_is_invalid() -> None:
    data = incident_data()
    data["analysis"]["cause_candidates"][0]["evidence_ids"] = []
    assert_invalid(data, "evidence_ids")


@pytest.mark.parametrize("confidence", [0.0, 1.0])
def test_confidence_at_the_limits_is_valid(confidence: float) -> None:
    data = incident_data()
    data["analysis"]["cause_candidates"] = [cause_data("C-1", "likely", confidence)]
    assert_valid(data)


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_confidence_out_of_range_is_invalid(confidence: float) -> None:
    data = incident_data()
    data["analysis"]["cause_candidates"] = [cause_data("C-1", "likely", confidence)]
    assert_invalid(data, "confidence")


@pytest.mark.parametrize(
    "path",
    [
        (),
        ("trigger",),
        ("impact",),
        ("impact", "affected_resources", 0),
        ("investigation_window",),
        ("timeline", 0),
        ("evidence", 0),
        ("evidence", 0, "datapoints", 0),
        ("evidence", 1),
        ("evidence", 1, "lines", 0),
        ("evidence", 2),
        ("evidence", 3),
        ("analysis",),
        ("analysis", "cause_candidates", 0),
        ("analysis", "recommended_actions", 0),
        ("feedback",),
        ("feedback", "cause_verdicts", 0),
    ],
    ids=str,
)
def test_unknown_field_is_invalid(path: tuple[str | int, ...]) -> None:
    data = incident_data()
    target: Any = data
    for key in path:
        target = target[key]
    target["unknown_field"] = "x"
    assert_invalid(data, "unknown_field")


def test_datetime_without_timezone_is_invalid() -> None:
    data = incident_data()
    data["updated_at"] = "2026-12-13T03:00:00"
    assert_invalid(data, "updated_at")


def test_datetime_is_stored_in_utc() -> None:
    data = incident_data()
    data["updated_at"] = "2026-12-13T12:00:00+09:00"
    assert dump(data).get("updated_at") == "2026-12-13T03:00:00Z"


@pytest.mark.parametrize(
    "incident_id",
    ["01JF3Q8Z5N6V7W8X9Y0ZABCDE", "01JF3Q8Z5N6V7W8X9Y0ZABCDEU", "81JF3Q8Z5N6V7W8X9Y0ZABCDEF"],
    ids=["too short", "letter outside ULID", "larger than 128 bits"],
)
def test_id_that_is_not_a_ulid_is_invalid(incident_id: str) -> None:
    data = incident_data()
    data["id"] = incident_id
    data["display_id"] = f"INC-20261213-{incident_id[-4:]}"
    assert_invalid(data, "String should match pattern")


# display_id


def test_display_id_uses_the_jst_date() -> None:
    data = incident_data()
    data["detected_at"] = "2026-12-13T15:00:00Z"
    data["display_id"] = "INC-20261214-CDEF"
    assert_valid(data)


@pytest.mark.parametrize(
    "display_id", ["INC-20261212-CDEF", "INC-20261213-ABCD", "INC-2026-12-13-CDEF"]
)
def test_display_id_that_does_not_match_is_invalid(display_id: str) -> None:
    data = incident_data()
    data["display_id"] = display_id
    assert_invalid(data, "display_id must be INC-20261213-CDEF")


# アラームの種類


ALARM_TYPES = ["metric", "metric_math", "anomaly_detection", "composite", "log"]
ALARM_FIELDS = ["namespace", "metric_name", "expression", "threshold", "comparison"]


@pytest.mark.parametrize("alarm_type", ALARM_TYPES)
def test_alarm_type_is_valid(alarm_type: str) -> None:
    data = incident_data()
    data["trigger"] = trigger_data(alarm_type)
    assert_valid(data)


@pytest.mark.parametrize("field", ALARM_FIELDS)
@pytest.mark.parametrize("alarm_type", ALARM_TYPES)
def test_alarm_type_with_wrong_fields_is_invalid(alarm_type: str, field: str) -> None:
    data = incident_data()
    trigger = trigger_data(alarm_type)
    if trigger[field] is None:
        trigger[field] = 1.0 if field == "threshold" else "x"
        message = f"{field} must be null when alarm_type is {alarm_type}"
    else:
        trigger[field] = None
        message = f"{field} is required when alarm_type is {alarm_type}"
    data["trigger"] = trigger
    assert_invalid(data, message)


# 発火の回数と時刻


def test_alarm_that_fired_again_is_valid() -> None:
    data = incident_data()
    data["trigger"] |= {"fired_count": 3, "last_fired_at": "2026-12-13T01:40:00Z"}
    assert_valid(data)


def test_fired_count_of_zero_is_invalid() -> None:
    data = incident_data()
    data["trigger"]["fired_count"] = 0
    assert_invalid(data, "trigger.fired_count")


def test_last_fired_at_before_the_first_alarm_is_invalid() -> None:
    data = incident_data()
    data["trigger"]["last_fired_at"] = "2026-12-13T01:07:59Z"
    assert_invalid(data, "last_fired_at must not be before state_changed_at")


@pytest.mark.parametrize("field", ["fired_count", "last_fired_at"])
def test_alarm_without_firing_record_is_invalid(field: str) -> None:
    data = incident_data()
    del data["trigger"][field]
    assert_invalid(data, f"trigger.{field}")


# 操作した人


@pytest.mark.parametrize("actor_id", ["00000000-0000-4000-8000-000000000002", None])
def test_user_event_may_have_an_actor_id(actor_id: str | None) -> None:
    data = incident_data()
    data["timeline"][0] |= {"actor": "user", "actor_id": actor_id}
    assert_valid(data)


@pytest.mark.parametrize("actor", ["system", "ai"])
def test_actor_id_of_a_non_user_is_invalid(actor: str) -> None:
    data = incident_data()
    data["timeline"][0] |= {"actor": actor, "actor_id": "someone"}
    assert_invalid(data, f"actor_id must be null when actor is {actor}")


# 状態の組み合わせ


def test_other_scenario_with_unsupported_analysis_is_valid() -> None:
    assert_valid(not_supported_incident())


@pytest.mark.parametrize("status", ["pending", "running", "succeeded", "failed"])
def test_other_scenario_with_analysis_is_invalid(status: str) -> None:
    data = incident_data() if status == "succeeded" else incident_with_analysis(status)
    data["scenario"] = "other"
    assert_invalid(data, "scenario other and analysis status not_supported must go together")


def test_unsupported_analysis_of_a_known_scenario_is_invalid() -> None:
    data = not_supported_incident()
    data["scenario"] = "alb_5xx_increase"
    assert_invalid(data, "scenario other and analysis status not_supported must go together")


def test_window_end_while_not_supported_is_invalid() -> None:
    data = not_supported_incident()
    data["investigation_window"]["end"] = "2026-12-13T01:10:00Z"
    assert_invalid(data, "investigation_window.end must be null when analysis is not_supported")


@pytest.mark.parametrize("status", ["pending", "running", "failed"])
def test_analysis_that_has_not_succeeded_is_valid(status: str) -> None:
    assert_valid(incident_with_analysis(status))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("conclusion", "inconclusive"),
        ("summary", "summary"),
        ("cause_candidates", [cause_data("C-1")]),
    ],
)
@pytest.mark.parametrize("status", ["pending", "running", "failed", "not_supported"])
def test_result_before_success_is_invalid(status: str, field: str, value: Any) -> None:
    data = incident_with_analysis(status)
    data["analysis"][field] = value
    assert_invalid(data, f"{field} must be empty when status is {status}")


@pytest.mark.parametrize("field", ["conclusion", "summary"])
def test_success_without_result_is_invalid(field: str) -> None:
    data = inconclusive_incident()
    data["analysis"][field] = None
    assert_invalid(data, f"{field} is required when status is succeeded")


@pytest.mark.parametrize("status", ["pending", "running", "not_supported"])
def test_error_before_failure_is_invalid(status: str) -> None:
    data = incident_with_analysis(status)
    data["analysis"]["error"] = "Timed out"
    assert_invalid(data, f"error must be empty when status is {status}")


def test_error_after_success_is_invalid() -> None:
    data = incident_data()
    data["analysis"]["error"] = "Timed out"
    assert_invalid(data, "error must be empty when status is succeeded")


def test_failure_without_error_is_invalid() -> None:
    data = incident_with_analysis("failed")
    data["analysis"]["error"] = None
    assert_invalid(data, "error is required when status is failed")


def test_inconclusive_without_causes_is_valid() -> None:
    assert_valid(inconclusive_incident())


@pytest.mark.parametrize(
    "causes", [[], [cause_data("C-1", "ruled_out")]], ids=["none", "ruled out"]
)
def test_identified_without_remaining_cause_is_invalid(causes: list[dict[str, Any]]) -> None:
    data = inconclusive_incident()
    data["analysis"] |= {"conclusion": "identified", "cause_candidates": causes}
    assert_invalid(data, "identified requires a cause that is not ruled out")


@pytest.mark.parametrize("status", ["running", "failed"])
def test_window_may_end_before_analysis_succeeds(status: str) -> None:
    data = incident_with_analysis(status)
    data["investigation_window"]["end"] = "2026-12-13T01:10:00Z"
    assert_valid(data)


def test_window_end_while_pending_is_invalid() -> None:
    data = incident_with_analysis("pending")
    data["investigation_window"]["end"] = "2026-12-13T01:10:00Z"
    assert_invalid(data, "investigation_window.end must be null when analysis is pending")


def test_success_without_window_end_is_invalid() -> None:
    data = incident_data()
    data["investigation_window"]["end"] = None
    assert_invalid(data, "investigation_window.end is required when analysis is succeeded")


# 原因候補の並び順


@pytest.mark.parametrize(
    "causes",
    [
        [cause_data("C-1", "possible", 0.9), cause_data("C-2", "likely", 0.5)],
        [cause_data("C-1", "ruled_out", 0.9), cause_data("C-2", "possible", 0.5)],
        [cause_data("C-1", "likely", 0.5), cause_data("C-2", "likely", 0.9)],
    ],
    ids=["possible before likely", "ruled_out before possible", "lower confidence first"],
)
def test_causes_out_of_order_are_invalid(causes: list[dict[str, Any]]) -> None:
    data = incident_data()
    data["analysis"]["cause_candidates"] = causes
    assert_invalid(data, "cause_candidates must be ordered by likelihood, then confidence")


# IncidentSummary


def test_summary_has_only_the_listed_fields() -> None:
    assert summarize(incident_data()) == {
        "id": "01JF3Q8Z5N6V7W8X9Y0ZABCDEF",
        "display_id": "INC-20261213-CDEF",
        "title": "ALB 5xx 増加 (shop-prod-alb)",
        "status": "open",
        "severity": "critical",
        "scenario": "alb_5xx_increase",
        "analysis_status": "succeeded",
        "conclusion": "identified",
        "top_cause": "title of C-1",
        "top_cause_likelihood": "likely",
        "recovered_at": None,
        "fired_count": 1,
        "last_fired_at": "2026-12-13T01:08:00Z",
        "confirmed_root_cause": None,
        "detected_at": "2026-12-13T01:08:00Z",
        "updated_at": "2026-12-13T03:00:00Z",
    }


def test_summary_shows_recurrence_and_the_confirmed_cause() -> None:
    data = incident_data()
    values = {
        "recovered_at": "2026-12-13T02:00:00Z",
        "fired_count": 3,
        "last_fired_at": "2026-12-13T01:40:00Z",
    }
    data["trigger"] |= values
    data["feedback"]["confirmed_root_cause"] = "confirmed cause"
    expected = values | {"confirmed_root_cause": "confirmed cause"}
    summary = summarize(data)
    assert {field: summary[field] for field in expected} == expected


def test_top_cause_is_likely_even_if_possible_has_higher_confidence() -> None:
    data = incident_data()
    data["analysis"]["cause_candidates"] = [
        cause_data("C-1", "likely", 0.5),
        cause_data("C-2", "possible", 0.9),
    ]
    summary = summarize(data)
    assert summary.get("top_cause") == "title of C-1"
    assert summary.get("top_cause_likelihood") == "likely"


def test_top_cause_likelihood_belongs_to_the_top_cause() -> None:
    data = incident_data()
    data["analysis"]["cause_candidates"] = [
        cause_data("C-1", "possible", 0.6),
        cause_data("C-2", "ruled_out", 0.9),
    ]
    summary = summarize(data)
    assert summary.get("top_cause") == "title of C-1"
    assert summary.get("top_cause_likelihood") == "possible"


def test_summary_without_remaining_cause_has_no_top_cause() -> None:
    data = inconclusive_incident()
    data["analysis"]["cause_candidates"] = [cause_data("C-1", "ruled_out")]
    summary = summarize(data)
    assert summary.get("conclusion") == "inconclusive"
    assert summary["top_cause"] is None
    assert summary["top_cause_likelihood"] is None


@pytest.mark.parametrize("status", ["pending", "running", "failed"])
def test_summary_has_no_conclusion_before_success(status: str) -> None:
    summary = summarize(incident_with_analysis(status))
    assert summary.get("analysis_status") == status
    assert summary["conclusion"] is None


# ID の形式


@pytest.mark.parametrize("bad_id", ["EV-0", "EV-", "ev-1", "C-1"])
def test_evidence_id_in_another_format_is_invalid(bad_id: str) -> None:
    data = incident_data()
    data["evidence"][1]["id"] = bad_id
    assert_invalid(data, "String should match pattern '^EV-")


def test_cause_id_in_another_format_is_invalid() -> None:
    data = incident_data()
    data["analysis"]["cause_candidates"][1]["id"] = "cause-2"
    assert_invalid(data, "String should match pattern '^C-")


def test_action_id_in_another_format_is_invalid() -> None:
    data = incident_data()
    data["analysis"]["recommended_actions"][0]["id"] = "action-1"
    assert_invalid(data, "String should match pattern '^A-")
