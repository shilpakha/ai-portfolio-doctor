"""Checks for the public demo server."""
import asyncio
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))
import web  # noqa: E402

client = TestClient(web.app)
UPLOAD = "/api/analytics/import-workbook"
HOLDING = {"asset_name": "A", "asset_type": "stock", "symbol": "A", "sector": "X", "quantity": 1, "purchase_price": 1, "current_price": 2}


def sheet(rows_xml):
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package = "http://schemas.openxmlformats.org/package/2006/relationships"
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{office}"><sheets><sheet name="Stock" sheetId="1" r:id="r"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{package}"><Relationship Id="r" Target="s.xml"/></Relationships>')
        archive.writestr("xl/s.xml", f'<worksheet xmlns="{main}"><sheetData>{rows_xml}</sheetData></worksheet>')
    return buffer.getvalue()


def upload(content):
    return client.post(UPLOAD, content=content, headers={"X-Filename": "a.xlsx"})


def test_page_is_served_in_public_mode_with_security_headers():
    page = client.get("/")
    assert page.status_code == 200 and "Portfolio Doctor" in page.text
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert "hosted: true" in client.get("/config.js").text


@pytest.mark.parametrize("path", ["/README.md", "/web.py", "/logic.test.js", "/../web.py", "/%2e%2e/web.py", "/docs", "/openapi.json", "/api/ai/report", "/.env"])
def test_nothing_else_is_public(path):
    assert client.get(path).status_code == 404


def test_diagnosis_works_and_is_not_cached():
    response = client.post("/api/analytics/diagnose", json={"holdings": [HOLDING]})
    assert response.status_code == 200
    assert response.json()["portfolio"]["totals"]["gain_loss"] == 1
    assert response.headers["cache-control"] == "no-store"


def test_large_requests_are_refused_even_without_a_declared_size():
    big = b"x" * (web.MAX_BODY_BYTES + 1)
    assert upload(big).status_code == 413
    assert upload(iter([big[:3_000_000], big[3_000_000:]])).status_code == 413


def test_excessive_input_is_refused_cleanly():
    assert client.post("/api/analytics/diagnose", json={"holdings": [HOLDING] * 2001}).status_code == 422
    assert client.post("/api/analytics/diagnose", json={"holdings": [{**HOLDING, "quantity": "1e500"}]}).status_code == 422
    assert "too large" in upload(sheet("<row><c><v>1</v></c></row>" * 1_200_000)).json()["detail"]
    assert "20,000 rows" in upload(sheet("<row><c><v>1</v></c></row>" * 20_002)).json()["detail"]
    assert "missing required columns" in upload(sheet('<row><c r="A1"><v>1</v></c><c r="XFD1"><v>1</v></c></row>' * 15_000)).json()["detail"]


def send_chunks(count, size=1_000_000):
    """Send a body in pieces and return the events in the order they happened."""
    events = []

    async def receive():
        events.append("read")
        return {"type": "http.request", "body": b"x" * size, "more_body": events.count("read") < count}

    async def send(message):
        events.append(message.get("status", "body"))

    scope = {"type": "http", "path": UPLOAD, "method": "POST", "headers": [(b"content-length", str(count * size).encode())]}
    asyncio.run(web.app(scope, receive, send))
    return events


def test_an_oversized_body_is_read_before_the_refusal():
    assert send_chunks(6) == ["read"] * 6 + [413, "body"]


def test_reading_stops_when_a_body_is_far_too_big():
    assert send_chunks(1000).count("read") == 9


def test_sample_workbook_downloads_and_imports():
    sample = client.get("/sample-portfolio.xlsx")
    assert sample.status_code == 200
    data = upload(sample.content).json()
    holdings = {item["asset_name"]: item for item in data["holdings"]}
    assert data["open_positions"] == 8
    assert float(holdings["Example Bank"]["purchase_price"]) == 700
    assert float(holdings["Example Medicines"]["purchase_price"]) == 1000  # Sold out, then bought again
    assert holdings["Example Energy"]["sector"] == "Energy"
    assert not any("no sector" in note for note in data["notes"])
    result = client.post("/api/analytics/diagnose", json={"holdings": data["holdings"]}).json()
    assert 0 < result["health_score"] <= 100
