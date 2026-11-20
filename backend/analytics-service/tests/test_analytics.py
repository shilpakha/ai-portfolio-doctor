from fastapi.testclient import TestClient

from app.calculations import calculate_portfolio
from app.main import app
from app.schemas import HoldingInput


def test_calculation_totals_returns_and_allocations():
    holdings = [
        HoldingInput(
            asset_name="Alpha", asset_type="stock", symbol="ALPHA", sector="Energy",
            quantity=10, purchase_price=100, current_price=120,
        ),
        HoldingInput(
            asset_name="Beta", asset_type="mutual_fund", symbol="BETA", sector="Index",
            quantity=2, purchase_price=500, current_price=450,
        ),
    ]

    result = calculate_portfolio(holdings)

    assert result.totals.total_invested == 2000
    assert result.totals.current_value == 2100
    assert result.totals.gain_loss == 100
    assert result.totals.return_percentage == 5
    assert result.allocations.by_asset_type[0].name == "stock"
    assert result.allocations.by_asset_type[0].percentage == 57.14
    assert result.holdings[1].gain_loss == -100
    assert result.holdings[1].return_percentage == -10


def test_zero_cost_basis_returns_null_percentage():
    result = calculate_portfolio([
        HoldingInput(
            asset_name="Bonus holding", asset_type="stock", symbol="BONUS", sector=None,
            quantity=1, purchase_price=0, current_price=10,
        )
    ])

    assert result.totals.total_invested == 0
    assert result.totals.return_percentage is None
    assert result.holdings[0].return_percentage is None


def test_workbook_upload_rejects_unsupported_file_and_corrupt_xlsx():
    client = TestClient(app)

    unsupported = client.post(
        "/api/analytics/import-workbook",
        content=b"not a workbook",
        headers={"X-Filename": "portfolio.csv"},
    )
    corrupt = client.post(
        "/api/analytics/import-workbook",
        content=b"not a workbook",
        headers={"X-Filename": "portfolio.xlsx"},
    )

    assert unsupported.status_code == 415
    assert "xlsx" in unsupported.json()["detail"]
    assert corrupt.status_code == 422
    assert "valid .xlsx" in corrupt.json()["detail"]
