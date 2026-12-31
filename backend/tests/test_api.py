"""docs/04-api.md の受け入れ条件を確かめる。"""

from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app, create_app, handler
from app.models import Incident, IncidentStatus, IncidentSummary
from app.repositories import IncidentPage, IncidentRepository
from app.repositories.mock import MockIncidentRepository, load_mock_incidents
from tests.dynamodb import fill, incidents_table
from tests.factories import incident_data

ORIGIN = "http://localhost:3000"
LIST = "/api/v1/incidents"
IDENTIFIED_ID = "01JF3Q8Z5N6V7W8X9Y0ZABCDEF"


class BrokenRepository:
    """想定外の例外を起こす実装。"""

    def list_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        limit: int = 20,
        next_token: str | None = None,
    ) -> IncidentPage:
        raise RuntimeError("secret detail")

    def get_incident(self, incident_id: str) -> Incident | None:
        raise RuntimeError("secret detail")


def make_client(repository: IncidentRepository, **settings: Any) -> TestClient:
    return TestClient(create_app(Settings(**settings), repository))


@pytest.fixture(params=["mock", "dynamodb"])
def client(request: pytest.FixtureRequest) -> Iterator[TestClient]:
    if request.param == "mock":
        yield make_client(MockIncidentRepository(load_mock_incidents()))
        return
    with incidents_table() as table:
        yield make_client(fill(table, load_mock_incidents()))


@pytest.fixture
def broken_client() -> TestClient:
    return make_client(BrokenRepository())


def assert_error(response: httpx.Response, status: int, code: str) -> None:
    body = response.json()
    assert (response.status_code, body) == (
        status,
        {"error": {"code": code, "message": body.get("error", {}).get("message")}},
    )
    assert isinstance(body["error"]["message"], str)


# 一覧


def test_list_returns_summaries_newest_first(client: TestClient) -> None:
    response = client.get(LIST)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"items", "next_token"}
    assert body["next_token"] is None
    assert [item["display_id"] for item in body["items"]] == [
        "INC-20261214-GHJK",
        "INC-20261213-CDEF",
        "INC-20261211-WXYZ",
        "INC-20261208-MNPQ",
    ]
    for item in body["items"]:
        assert set(item) == set(IncidentSummary.model_fields)


def test_list_item_matches_the_example_in_the_design(client: TestClient) -> None:
    items = client.get(LIST).json().get("items", [])
    assert {
        "id": IDENTIFIED_ID,
        "display_id": "INC-20261213-CDEF",
        "title": "ALB 5xx 増加 (shop-prod-alb)",
        "status": "open",
        "severity": "critical",
        "scenario": "alb_5xx_increase",
        "analysis_status": "succeeded",
        "conclusion": "identified",
        "top_cause": "直近のデプロイ (shop-api:42) の環境変数の設定漏れ",
        "top_cause_likelihood": "likely",
        "recovered_at": None,
        "fired_count": 1,
        "last_fired_at": "2026-12-13T01:08:00Z",
        "confirmed_root_cause": None,
        "detected_at": "2026-12-13T01:08:00Z",
        "updated_at": "2026-12-13T01:11:30Z",
    } in items


def test_list_filters_by_status(client: TestClient) -> None:
    response = client.get(LIST, params={"status": "open"})
    assert response.status_code == 200
    assert [item["status"] for item in response.json()["items"]] == ["open", "open"]


def test_list_without_match_is_empty() -> None:
    response = make_client(MockIncidentRepository([])).get(LIST)
    assert (response.status_code, response.json()) == (200, {"items": [], "next_token": None})


def test_list_returns_20_items_by_default() -> None:
    incidents = []
    for number in range(21):
        data = incident_data()
        suffix = f"{number:04d}"
        data |= {
            "id": f"01JF3Q8Z5N6V7W8X9Y0ZAB{suffix}",
            "display_id": f"INC-20261213-{suffix}",
        }
        incidents.append(Incident.model_validate(data))
    response = make_client(MockIncidentRepository(incidents)).get(LIST)
    assert response.status_code == 200
    assert len(response.json()["items"]) == 20
    assert response.json()["next_token"] is not None


def test_list_can_be_read_page_by_page(client: TestClient) -> None:
    params: dict[str, Any] = {"limit": 1}
    ids = []
    for _ in range(4):
        response = client.get(LIST, params=params)
        assert response.status_code == 200
        ids += [item["id"] for item in response.json()["items"]]
        params["next_token"] = response.json()["next_token"]
    assert params["next_token"] is None
    assert ids == [item["id"] for item in client.get(LIST).json()["items"]]


def test_unknown_query_parameter_is_ignored(client: TestClient) -> None:
    assert client.get(LIST, params={"unknown": "x"}).status_code == 200


# 詳細


def test_detail_returns_every_field_including_null(client: TestClient) -> None:
    expected = next(i for i in load_mock_incidents() if i.id == IDENTIFIED_ID)
    response = client.get(f"{LIST}/{IDENTIFIED_ID}")
    assert response.status_code == 200
    body = response.json()
    assert body == expected.model_dump(mode="json")
    assert set(body) == set(Incident.model_fields)
    assert body["resolved_at"] is None
    assert body["trigger"]["expression"] is None


def test_datetime_is_utc_with_z(client: TestClient) -> None:
    response = client.get(f"{LIST}/{IDENTIFIED_ID}")
    assert response.json().get("detected_at") == "2026-12-13T01:08:00Z"


def test_detail_of_failed_analysis_is_ok(client: TestClient) -> None:
    response = client.get(f"{LIST}/01JEZN4T8R2M5K7H3G9FCBWXYZ")
    assert response.status_code == 200
    assert response.json()["analysis"]["status"] == "failed"
    assert response.json()["analysis"]["error"]


@pytest.mark.parametrize(
    "incident_id", ["01JF3Q8Z5N6V7W8X9Y0ZABZZZZ", "not-a-ulid", "INC-20261213-CDEF"]
)
def test_unknown_incident(client: TestClient, incident_id: str) -> None:
    assert_error(client.get(f"{LIST}/{incident_id}"), 404, "incident_not_found")


# エラー


@pytest.mark.parametrize(
    "params",
    [
        {"status": "unknown"},
        {"limit": "0"},
        {"limit": "101"},
        {"limit": "abc"},
        {"next_token": "unreadable"},
    ],
    ids=str,
)
def test_invalid_query_parameter(client: TestClient, params: dict[str, str]) -> None:
    assert_error(client.get(LIST, params=params), 422, "invalid_request")


def test_limit_of_100_is_allowed(client: TestClient) -> None:
    assert client.get(LIST, params={"limit": "100"}).status_code == 200


def test_next_token_with_another_status(client: TestClient) -> None:
    token = client.get(LIST, params={"status": "open", "limit": 1}).json().get("next_token")
    assert token
    response = client.get(LIST, params={"status": "resolved", "next_token": token})
    assert_error(response, 422, "invalid_request")


@pytest.mark.parametrize("path", ["/unknown", "/api/incidents", f"{LIST}/"])
def test_unknown_path(client: TestClient, path: str) -> None:
    assert_error(client.get(path, follow_redirects=False), 404, "not_found")


def test_unsupported_method(client: TestClient) -> None:
    assert_error(client.post(LIST), 405, "method_not_allowed")


@pytest.mark.parametrize("path", [LIST, f"{LIST}/{IDENTIFIED_ID}"])
def test_unexpected_error_hides_the_detail_but_logs_it(
    broken_client: TestClient, path: str, caplog: pytest.LogCaptureFixture
) -> None:
    response = broken_client.get(path)
    assert_error(response, 500, "internal_error")
    assert "secret detail" not in response.text
    assert "secret detail" in caplog.text


# 共通


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok", "data_source": "mock"})


def test_cors_header_for_allowed_origin(client: TestClient, broken_client: TestClient) -> None:
    ok = client.get(LIST, headers={"Origin": ORIGIN})
    assert (ok.status_code, ok.headers.get("access-control-allow-origin")) == (200, ORIGIN)
    failed = broken_client.get(LIST, headers={"Origin": ORIGIN})
    assert (failed.status_code, failed.headers.get("access-control-allow-origin")) == (500, ORIGIN)


def test_no_cors_header_for_other_origins(client: TestClient) -> None:
    response = client.get(LIST, headers={"Origin": "https://other.example.com"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_cors_origins_are_separated_by_commas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AISRE_CORS_ORIGINS", "https://a.example.com, https://b.example.com")
    client = make_client(MockIncidentRepository([]))
    for origin in ["https://a.example.com", "https://b.example.com"]:
        response = client.get("/health", headers={"Origin": origin})
        assert response.headers.get("access-control-allow-origin") == origin
    response = client.get("/health", headers={"Origin": ORIGIN})
    assert "access-control-allow-origin" not in response.headers


def test_openapi_describes_the_error_format(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    assert set(schema["paths"]) == {"/health", LIST, f"{LIST}/{{incident_id}}"}
    for operations in schema["paths"].values():
        for status, response in operations["get"]["responses"].items():
            ref = response["content"]["application/json"]["schema"].get("$ref", "")
            assert ref.endswith("/ErrorResponse") == (status != "200")
    assert "HTTPValidationError" not in schema["components"]["schemas"]
    assert schema["components"]["schemas"]["ErrorResponse"]["required"] == ["error"]


def test_openapi_has_only_get(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert paths
    assert {method for operations in paths.values() for method in operations} == {"get"}


# docs/02-architecture.md: ローカルと Lambda の両方から起動できる


def test_same_app_runs_locally_and_on_lambda() -> None:
    event = {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": "/health",
        "rawQueryString": "",
        "headers": {"host": "example.com"},
        "requestContext": {
            "http": {
                "method": "GET",
                "path": "/health",
                "protocol": "HTTP/1.1",
                "sourceIp": "192.0.2.1",
            },
        },
        "isBase64Encoded": False,
    }
    local = TestClient(app).get("/health")
    on_lambda = handler(event, None)
    assert local.status_code == 200
    assert on_lambda.get("statusCode") == 200
    assert on_lambda["body"] == local.text


def test_openapi_says_that_no_field_is_omitted(client: TestClient) -> None:
    """値がないフィールドは null で返る。画面の型で、省略の可能性をなくすために確かめる。"""
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    for name, schema in schemas.items():
        assert set(schema.get("properties", {})) == set(schema.get("required", [])), name
