from types import SimpleNamespace

from fastapi.testclient import TestClient
from openai import OpenAIError

from app import main
from app.schemas import AIReportDraft, RiskExplanationDraft


client = TestClient(main.app)


def valid_context():
    return {
        "portfolio": {
            "totals": {"total_invested": 100, "current_value": 110, "gain_loss": 10, "return_percentage": 10},
            "allocations": {"by_asset_type": [], "by_sector": []},
            "holdings": [],
        },
        "health_score": 85,
        "findings": [{
            "rule": "single_stock_concentration",
            "severity": "high",
            "title": "Concentration",
            "description": "One holding is concentrated.",
            "actual_percentage": 30,
            "threshold_percentage": 20,
            "related_holdings": ["Alpha"],
        }],
    }


class MockResponses:
    def __init__(self, parsed):
        self.parsed = parsed

    async def parse(self, **_kwargs):
        if isinstance(self.parsed, BaseException):
            raise self.parsed
        return SimpleNamespace(output=[SimpleNamespace(
            type="message",
            content=[SimpleNamespace(type="output_text", parsed=self.parsed)],
        )])


class MockClient:
    def __init__(self, parsed):
        self.responses = MockResponses(parsed)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None


def test_report_strips_text_and_maps_explanations(monkeypatch):
    monkeypatch.setattr(main.settings, "OPENAI_API_KEY", "test-key")
    draft = AIReportDraft(
        summary=" A measured summary. ",
        risk_explanations=[RiskExplanationDraft(finding_index=0, explanation=" Review Alpha. ")],
        recommendations=[" Review exposure. ", "  "],
    )
    monkeypatch.setattr(main, "get_ai_client", lambda: MockClient(draft))

    response = client.post("/api/ai/report", json={"context": valid_context()})

    assert response.status_code == 200
    assert response.json()["summary"] == "A measured summary."
    assert response.json()["risk_explanations"][0]["explanation"] == "Review Alpha."
    assert response.json()["recommendations"] == ["Review exposure."]


def test_report_rejects_incomplete_ai_explanations(monkeypatch):
    monkeypatch.setattr(main.settings, "OPENAI_API_KEY", "test-key")
    draft = AIReportDraft(summary="Summary", risk_explanations=[], recommendations=[])
    monkeypatch.setattr(main, "get_ai_client", lambda: MockClient(draft))

    response = client.post("/api/ai/report", json={"context": valid_context()})

    assert response.status_code == 502
    assert "every portfolio finding" in response.json()["detail"]


def test_ai_routes_report_missing_key_as_service_unavailable(monkeypatch):
    monkeypatch.setattr(main.settings, "OPENAI_API_KEY", "")

    response = client.post("/api/ai/report", json={"context": valid_context()})

    assert response.status_code == 503
    assert "no API key" in response.json()["detail"]


def test_ai_report_explains_exhausted_provider_credits(monkeypatch):
    monkeypatch.setattr(main.settings, "OPENAI_API_KEY", "test-key")
    error = OpenAIError("provider account out of credits")
    error.status_code = 429
    error.code = "credit_balance_exhausted"
    monkeypatch.setattr(main, "get_ai_client", lambda: MockClient(error))

    response = client.post("/api/ai/report", json={"context": valid_context()})

    assert response.status_code == 503
    assert "no credits remaining" in response.json()["detail"]
