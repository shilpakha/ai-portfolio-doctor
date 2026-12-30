from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile
from xml.sax.saxutils import escape

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.workbook_import import WorkbookImportError, import_portfolio_workbook

HEADERS = ["Company Name", "Type", "Quantity", "Average Buy Price", "Invested Value", "CMP"]


def workbook(rows, headers=HEADERS):
    """Build a small .xlsx file with one Stock tab."""
    def cell(value):
        if isinstance(value, str):
            return f'<c t="inlineStr"><is><t>{escape(value)}</t></is></c>'
        return f"<c><v>{value}</v></c>"

    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package = "http://schemas.openxmlformats.org/package/2006/relationships"
    data = "".join(f"<row>{''.join(cell(value) for value in row)}</row>" for row in [headers, *rows])
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{office}"><sheets><sheet name="Stock" sheetId="1" r:id="r1"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{package}"><Relationship Id="r1" Target="sheet1.xml"/></Relationships>')
        archive.writestr("xl/sheet1.xml", f'<worksheet xmlns="{main}"><sheetData>{data}</sheetData></worksheet>')
    return buffer.getvalue()


def trade(kind, quantity, price, *day):
    return ["ABC", kind, quantity, price, quantity * price, 200, *day]


def only_holding(rows, headers=HEADERS):
    result = import_portfolio_workbook(workbook(rows, headers))
    assert len(result.holdings) == 1
    return result.holdings[0], " ".join(result.notes)


def test_buying_again_after_selling_everything_starts_a_new_cost():
    holding, notes = only_holding([trade("BUY", 10, 100), trade("SELL", 10, 150), trade("BUY", 10, 200)])
    assert holding.quantity == 10
    assert holding.purchase_price == 200
    assert "top to bottom" in notes


def test_partial_sale_keeps_average_then_later_buy_changes_it():
    holding, _ = only_holding([
        trade("BUY", 10, 100), trade("BUY", 10, 200), trade("SELL", 10, 250), trade("BUY", 10, 300),
    ])
    assert holding.quantity == 20
    assert holding.purchase_price == 225  # 10 left at 150, then 10 more at 300


def test_dates_decide_the_order_whatever_the_row_order():
    newest_first = [
        trade("BUY", 10, 200, "05-03-2026"), trade("SELL", 10, 150, "10-02-2026"), trade("BUY", 10, 100, "20-01-2026"),
    ]
    holding, notes = only_holding(newest_first, [*HEADERS, "Date"])
    assert holding.purchase_price == 200
    assert "no usable dates" not in notes

    serials = [trade("BUY", 10, 200, 46086), trade("SELL", 10, 150, 46063), trade("BUY", 10, 100, 46042)]
    assert only_holding(serials, [*HEADERS, "Date"])[0].purchase_price == 200


def test_same_day_sale_listed_before_the_purchase():
    rows = [trade("SELL", 5, 120, "2026-01-05"), trade("BUY", 10, 100, "2026-01-05")]
    holding, _ = only_holding(rows, [*HEADERS, "Date"])
    assert (holding.quantity, holding.purchase_price) == (5, 100)


def test_newest_first_rows_without_dates_are_read_from_the_bottom():
    holding, notes = only_holding([trade("BUY", 10, 300), trade("SELL", 5, 250), trade("BUY", 5, 100)])
    # Top to bottom also works here, so it is preferred.
    assert "top to bottom" in notes
    holding, notes = only_holding([trade("SELL", 5, 250), trade("BUY", 10, 100)])
    assert holding.purchase_price == 100
    assert "bottom to top" in notes


def test_impossible_order_is_reported():
    rows = [trade("SELL", 5, 100), trade("BUY", 10, 100), trade("BUY", 10, 200), trade("SELL", 5, 100)]
    holding, notes = only_holding(rows)
    assert holding.purchase_price == 150
    assert "Check the purchase price" in notes


def test_bonus_shares_lower_the_average_cost():
    holding, _ = only_holding([trade("BUY", 10, 100), trade("BONUS", 10, 0)])
    assert (holding.quantity, holding.purchase_price) == (20, Decimal("50"))


def test_selling_more_than_bought_is_rejected():
    with pytest.raises(WorkbookImportError, match="exceeds"):
        import_portfolio_workbook(workbook([trade("BUY", 5, 100), trade("SELL", 6, 100)]))


def test_file_name_in_another_alphabet_is_accepted():
    response = TestClient(app).post(
        "/api/analytics/import-workbook",
        content=workbook([trade("BUY", 10, 100)]),
        headers={"X-Filename": "%E0%A4%AA%E0%A5%8B%E0%A4%B0%E0%A5%8D%E0%A4%9F.xlsx"},
    )
    assert response.status_code == 200


def test_optional_sector_column_is_read_and_excel_errors_are_ignored():
    rows = [[*trade("BUY", 10, 100), "#N/A"], [*trade("BUY", 10, 100), " Energy "]]
    holding, notes = only_holding(rows, [*HEADERS, "Sector"])
    assert holding.sector == "Energy"
    assert "no sector" not in notes


def test_missing_sectors_are_mentioned_in_the_notes():
    holding, notes = only_holding([trade("BUY", 10, 100)])
    assert holding.sector is None
    assert "1 share(s) have no sector" in notes
