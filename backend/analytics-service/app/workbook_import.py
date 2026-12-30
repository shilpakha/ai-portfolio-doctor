from collections import Counter
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
import posixpath
import re
from zipfile import BadZipFile, ZipFile
from xml.etree import ElementTree as ET

from pydantic import ValidationError

from .schemas import MAX_AMOUNT, HoldingInput, WorkbookImportResponse


MAX_WORKBOOK_BYTES = 20 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024
MAX_ROWS = 20_000
MAX_READ_COLUMNS = 256  # Columns further right are ignored
SOURCE_TABS = {
    "Stock": "stock",
    "MF": "mutual_fund",
    "Gold": "gold",
    "Liquid Funds": "liquid_fund",
}
DATE_HEADERS = ("date", "transaction date", "trade date", "purchase date", "buy date")
SECTOR_HEADERS = ("sector", "industry")
TRANSACTION_TYPES = {"BUY", "SIP", "SELL", "BONUS", "SPLIT"}
DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%b-%Y", "%d %b %Y", "%d-%b-%y")
MAX_COLUMNS = 16384  # Excel's own limit
ZERO = Decimal("0")
MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
DOC_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


def _tag(namespace: str, name: str) -> str:
    return f"{{{namespace}}}{name}"


def _column_index(cell_reference: str) -> int:
    letters = re.match(r"[A-Z]+", cell_reference.upper())
    if not letters:
        raise WorkbookImportError("The workbook contains a cell with an invalid reference.")
    index = 0
    for letter in letters.group(0):
        index = index * 26 + ord(letter) - ord("A") + 1
        if index > MAX_COLUMNS:
            raise WorkbookImportError("The workbook contains a cell with an invalid reference.")
    return index - 1


def _xlsx_sheets(contents: bytes) -> dict[str, list[tuple]]:
    try:
        archive = ZipFile(BytesIO(contents))
    except BadZipFile as error:
        raise WorkbookImportError("The file could not be read as a valid .xlsx workbook.") from error

    with archive:
        if sum(entry.file_size for entry in archive.infolist()) > MAX_UNCOMPRESSED_BYTES:
            raise WorkbookImportError("The uncompressed workbook is too large to process safely.")
        try:
            workbook_xml = ET.fromstring(archive.read("xl/workbook.xml"))
            relationships_xml = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        except (KeyError, ET.ParseError) as error:
            raise WorkbookImportError("The file is missing required Excel workbook data.") from error

        relationships = {
            relation.attrib["Id"]: relation.attrib["Target"]
            for relation in relationships_xml.findall(_tag(PKG_REL_NS, "Relationship"))
            if "Id" in relation.attrib and "Target" in relation.attrib
        }
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            try:
                strings_xml = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            except ET.ParseError as error:
                raise WorkbookImportError("The workbook contains invalid shared string data.") from error
            shared_strings = [
                "".join(text.text or "" for text in item.iter(_tag(MAIN_NS, "t")))
                for item in strings_xml.findall(_tag(MAIN_NS, "si"))
            ]

        sheets: dict[str, list[tuple]] = {}
        for sheet in workbook_xml.findall(f"{_tag(MAIN_NS, 'sheets')}/{_tag(MAIN_NS, 'sheet')}"):
            name = sheet.attrib.get("name", "")
            relation_id = sheet.attrib.get(_tag(DOC_REL_NS, "id"))
            target = relationships.get(relation_id or "")
            if not name or not target:
                continue
            if name not in SOURCE_TABS:
                sheets[name] = []  # Only its name is needed, for the notes
                continue
            sheet_path = (
                target.lstrip("/")
                if target.startswith("/")
                else posixpath.normpath(posixpath.join("xl", target))
            )
            try:
                sheet_xml = ET.fromstring(archive.read(sheet_path))
            except (KeyError, ET.ParseError) as error:
                raise WorkbookImportError(f"The {name} tab could not be read.") from error

            rows: list[tuple] = []
            for row in sheet_xml.findall(f"{_tag(MAIN_NS, 'sheetData')}/{_tag(MAIN_NS, 'row')}"):
                cells: dict[int, object] = {}
                next_column = 0
                for cell in row.findall(_tag(MAIN_NS, "c")):
                    reference = cell.attrib.get("r", "")
                    column = _column_index(reference) if reference else next_column
                    next_column = column + 1
                    if column >= MAX_READ_COLUMNS:
                        continue
                    cell_type = cell.attrib.get("t", "")
                    if cell_type == "inlineStr":
                        value = "".join(
                            text.text or ""
                            for text in cell.iter(_tag(MAIN_NS, "t"))
                        )
                    else:
                        value_node = cell.find(_tag(MAIN_NS, "v"))
                        value = value_node.text if value_node is not None else None
                        if cell_type == "s" and value is not None:
                            try:
                                value = shared_strings[int(value)]
                            except (ValueError, IndexError) as error:
                                raise WorkbookImportError("The workbook contains an invalid shared string reference.") from error
                        elif cell_type == "b" and value is not None:
                            value = value == "1"
                    cells[column] = value
                if len(rows) > MAX_ROWS:
                    raise WorkbookImportError(f"The {name} tab has more than {MAX_ROWS:,} rows.")
                if cells:
                    row_width = max(cells) + 1
                    rows.append(tuple(cells.get(index) for index in range(row_width)))
            sheets[name] = rows
        return sheets


class WorkbookImportError(ValueError):
    """A user-facing problem with a workbook or its transaction data."""


def _header(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().casefold()


def _decimal(value: object, *, sheet: str, row_number: int, label: str) -> Decimal:
    if value is None or isinstance(value, bool):
        raise WorkbookImportError(f"{sheet} row {row_number}: missing {label}.")
    try:
        result = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        raise WorkbookImportError(f"{sheet} row {row_number}: {label} must be numeric.") from None
    if not result.is_finite():
        raise WorkbookImportError(f"{sheet} row {row_number}: {label} must be a finite number.")
    if abs(result) > MAX_AMOUNT:
        raise WorkbookImportError(f"{sheet} row {row_number}: {label} is too large.")
    return result


def _date(value: object) -> date | None:
    """Read an Excel date number or a day-first text date. Returns None if it is neither."""
    text = str(value or "").strip()
    try:
        serial = float(text)
        return date(1899, 12, 30) + timedelta(days=int(serial)) if 1 <= serial < 2958466 else None
    except ValueError:
        pass
    for style in DATE_FORMATS:
        try:
            return datetime.strptime(text.split("T")[0].removesuffix(" 00:00:00"), style).date()
        except ValueError:
            continue
    return None


def _running_cost(transactions: list[dict]) -> Decimal | None:
    """Cost of the shares still held, taking each sale out at the average cost at that moment.

    Returns None when a sale comes before the shares were bought, so the order must be wrong.
    """
    shares = cost = ZERO
    for item in transactions:
        if not item["is_sale"]:
            shares += item["quantity"]
            cost += item["cost"]
        elif item["quantity"] > shares:
            return None
        elif item["quantity"] == shares:
            shares = cost = ZERO
        else:
            cost -= cost * item["quantity"] / shares
            shares -= item["quantity"]
    return cost


def _cost_basis(transactions: list[dict]) -> tuple[Decimal, str]:
    """Return the cost of the open shares, and how the order of the transactions was decided."""
    if not any(item["is_sale"] for item in transactions):
        return sum((item["cost"] for item in transactions), ZERO), "no_sales"

    if all(item["date"] for item in transactions):
        by_date = sorted(transactions, key=lambda item: item["date"])
        buys_first = sorted(transactions, key=lambda item: (item["date"], item["is_sale"]))
        attempts = [(by_date, "dates"), (buys_first, "dates")]
    else:
        attempts = [(transactions, "rows"), (transactions[::-1], "rows_reversed")]
    for ordered, method in attempts:
        cost = _running_cost(ordered)
        if cost is not None:
            return cost, method

    bought = [item for item in transactions if not item["is_sale"]]
    shares = sum((item["quantity"] for item in bought), ZERO)
    sold = sum((item["quantity"] for item in transactions if item["is_sale"]), ZERO)
    return sum((item["cost"] for item in bought), ZERO) * (shares - sold) / shares, "pooled"


def _read_rows(sheet_rows: list[tuple], sheet_name: str) -> tuple[dict[str, int], list[tuple[int, tuple]]]:
    if not sheet_rows:
        raise WorkbookImportError(f"The {sheet_name} tab is empty.")
    first_row = sheet_rows[0]
    headers = {_header(value): index for index, value in enumerate(first_row) if value is not None}
    aliases = {
        "asset_name": ("company name", "mf name"),
        "transaction_type": ("type",),
        "quantity": ("quantity",),
        "buy_price": ("average buy price", "avg buy nav", "average buy nav"),
        "invested_value": ("invested value",),
        "current_price": ("cmp", "current nav", "current price"),
    }
    columns: dict[str, int] = {}
    missing: list[str] = []
    for field, names in aliases.items():
        match = next((headers[name] for name in names if name in headers), None)
        if match is None:
            missing.append(" or ".join(names))
        else:
            columns[field] = match
    date_column = next((headers[name] for name in DATE_HEADERS if name in headers), None)
    if date_column is not None:
        columns["date"] = date_column
    sector_column = next((headers[name] for name in SECTOR_HEADERS if name in headers), None)
    if sector_column is not None:
        columns["sector"] = sector_column
    if missing:
        raise WorkbookImportError(
            f"The {sheet_name} tab is missing required columns: {', '.join(missing)}."
        )
    return columns, [
        (row_number, row)
        for row_number, row in enumerate(sheet_rows[1:], start=2)
        if any(value is not None for value in row)
    ]


def import_portfolio_workbook(contents: bytes) -> WorkbookImportResponse:
    try:
        workbook_sheets = _xlsx_sheets(contents)
    except WorkbookImportError:
        raise
    except (OSError, ValueError, ET.ParseError) as error:
        raise WorkbookImportError("The file could not be read as a valid .xlsx workbook.") from error

    source_sheets = [name for name in SOURCE_TABS if name in workbook_sheets]
    if not source_sheets:
        raise WorkbookImportError(
            "No supported asset tabs were found. Include one or more of: Stock, MF, Gold, Liquid Funds."
        )

    positions: dict[tuple[str, str], dict] = {}
    transaction_rows = 0
    closed_positions = 0
    inconsistent_price_groups = 0

    for sheet_name in source_sheets:
        columns, rows = _read_rows(workbook_sheets[sheet_name], sheet_name)
        for row_number, row in rows:
            name_value = row[columns["asset_name"]] if columns["asset_name"] < len(row) else None
            type_value = row[columns["transaction_type"]] if columns["transaction_type"] < len(row) else None
            name = str(name_value or "").strip()
            transaction_type = str(type_value or "").strip().upper()
            # Blank footer/total rows are not transactions.
            if not name or not transaction_type:
                continue
            if transaction_type not in TRANSACTION_TYPES:
                raise WorkbookImportError(
                    f"{sheet_name} row {row_number}: unsupported transaction type '{transaction_type}'."
                )

            quantity = _decimal(
                row[columns["quantity"]] if columns["quantity"] < len(row) else None,
                sheet=sheet_name,
                row_number=row_number,
                label="quantity",
            )
            if quantity <= ZERO:
                raise WorkbookImportError(f"{sheet_name} row {row_number}: quantity must be greater than zero.")
            buy_price = _decimal(
                row[columns["buy_price"]] if columns["buy_price"] < len(row) else None,
                sheet=sheet_name,
                row_number=row_number,
                label="average buy price",
            )
            invested_value = _decimal(
                row[columns["invested_value"]] if columns["invested_value"] < len(row) else None,
                sheet=sheet_name,
                row_number=row_number,
                label="invested value",
            )
            current_price = _decimal(
                row[columns["current_price"]] if columns["current_price"] < len(row) else None,
                sheet=sheet_name,
                row_number=row_number,
                label="current price",
            )
            if buy_price < ZERO or invested_value < ZERO or current_price < ZERO:
                raise WorkbookImportError(
                    f"{sheet_name} row {row_number}: prices and invested value cannot be negative."
                )

            key = (SOURCE_TABS[sheet_name], name.casefold())
            position = positions.setdefault(
                key,
                {
                    "name": name,
                    "asset_type": SOURCE_TABS[sheet_name],
                    "transactions": [],
                    "prices": [],
                    "sector": None,
                },
            )
            cost = invested_value
            if transaction_type in {"BUY", "SIP"} and invested_value == ZERO:
                cost = quantity * buy_price
            position["transactions"].append({
                "date": _date(row[columns["date"]]) if "date" in columns and columns["date"] < len(row) else None,
                "is_sale": transaction_type == "SELL",
                "quantity": quantity,
                "cost": cost,
            })
            position["prices"].append(current_price)
            if "sector" in columns and columns["sector"] < len(row):
                sector = str(row[columns["sector"]] or "").strip()
                if sector and not sector.startswith("#"):  # Skip Excel errors such as #N/A
                    position["sector"] = position["sector"] or sector
            transaction_rows += 1

    holdings: list[HoldingInput] = []
    order_methods: Counter[str] = Counter()
    for position in positions.values():
        remaining_quantity = sum(
            (-item["quantity"] if item["is_sale"] else item["quantity"] for item in position["transactions"]), ZERO
        )
        if remaining_quantity < ZERO:
            raise WorkbookImportError(
                f"{position['name']}: sold quantity exceeds the quantity acquired. Check the transaction rows."
            )
        if remaining_quantity == ZERO:
            closed_positions += 1
            continue

        cost, method = _cost_basis(position["transactions"])
        order_methods[method] += 1
        average_cost = cost / remaining_quantity
        price_counts = Counter(position["prices"])
        highest_count = max(price_counts.values())
        current_price = next(price for price in reversed(position["prices"]) if price_counts[price] == highest_count)
        if len(price_counts) > 1:
            inconsistent_price_groups += 1

        try:
            holding = HoldingInput(
                asset_name=position["name"],
                asset_type=position["asset_type"],
                symbol=position["name"],
                sector=position["sector"],
                quantity=remaining_quantity,
                purchase_price=average_cost,
                current_price=current_price,
            )
        except ValidationError as error:
            raise WorkbookImportError(
                f"{position['name'][:60]}: the name or sector is too long, or its quantity or price is too large."
            ) from error
        holdings.append(holding)

    if not holdings:
        raise WorkbookImportError("No open positions were found in the supported asset tabs.")

    holdings.sort(key=lambda holding: (holding.asset_type, holding.asset_name.casefold()))
    notes = [
        "Buy and SIP rows add shares and invested value. Bonus and split rows add shares with their recorded invested value.",
        "Each sale removes shares at their average cost at that time. This is a portfolio summary, not tax-lot accounting.",
    ]
    if order_methods["rows"]:
        notes.append(
            f"{order_methods['rows']} position(s) with sales had no usable dates, so rows were read from top to bottom, oldest first."
        )
    if order_methods["rows_reversed"]:
        notes.append(
            f"{order_methods['rows_reversed']} position(s) with sales had no usable dates and looked newest first, so rows were read from bottom to top."
        )
    if order_methods["pooled"]:
        notes.append(
            f"Check the purchase price of {order_methods['pooled']} position(s): sales appear before purchases, so one average across all purchases was used."
        )
    if "Combined Report" in workbook_sheets:
        notes.append("Combined Report was ignored because it repeats transaction data from the individual asset tabs.")
    if "Dividend" in workbook_sheets:
        notes.append("Dividend was ignored because dividend income is not an open holding.")
    known_tabs = set(SOURCE_TABS) | {"Dividend", "Combined Report"}
    other_tabs = [name for name in workbook_sheets if name not in known_tabs]
    if other_tabs:
        notes.append(f"Other tabs were ignored: {', '.join(other_tabs)}.")
    without_sector = sum(holding.asset_type == "stock" and not holding.sector for holding in holdings)
    if without_sector:
        notes.append(f"{without_sector} share(s) have no sector. Choose sectors on the dashboard, or add a Sector column to the Stock tab.")
    if closed_positions:
        notes.append(f"{closed_positions} fully sold position(s) were excluded from the open holdings.")
    if inconsistent_price_groups:
        notes.append(
            f"{inconsistent_price_groups} position(s) had more than one current price; the most frequent recorded price was used, with the last occurrence breaking ties."
        )

    return WorkbookImportResponse(
        holdings=holdings,
        source_sheets=source_sheets,
        transaction_rows=transaction_rows,
        open_positions=len(holdings),
        closed_positions_excluded=closed_positions,
        notes=notes,
    )
