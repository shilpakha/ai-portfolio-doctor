from collections import defaultdict
from decimal import Decimal

from .calculations import calculate_portfolio
from .schemas import (
    DiagnosisRequest,
    DiagnosisResponse,
    DiagnosticFinding,
    PortfolioCalculationResponse,
)


ZERO = Decimal("0")
DEDUCTIONS = {"high": 15, "medium": 7, "low": 3, "informational": 0}


def _key(value: str | None) -> str:
    return (value or "").strip().casefold()


def _label(value: str) -> str:
    text = value.replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def _severity_for_excess(
    excess: Decimal,
    high_deviation: Decimal,
) -> str:
    return "high" if excess > high_deviation else "medium"


def _finding(
    rule: str,
    severity: str,
    title: str,
    description: str,
    *,
    actual: Decimal | None = None,
    threshold: Decimal | None = None,
    related: list[str] | None = None,
) -> DiagnosticFinding:
    return DiagnosticFinding(
        rule=rule,
        severity=severity,  # validated by the response schema
        title=title,
        description=description,
        actual_percentage=float(actual) if actual is not None else None,
        threshold_percentage=float(threshold) if threshold is not None else None,
        related_holdings=related or [],
    )


def _add_concentration_findings(
    request: DiagnosisRequest,
    portfolio: PortfolioCalculationResponse,
    findings: list[DiagnosticFinding],
) -> None:
    stock_values: dict[str, Decimal] = defaultdict(lambda: ZERO)
    stock_names: dict[str, list[str]] = defaultdict(list)
    sector_values: dict[str, Decimal] = defaultdict(lambda: ZERO)
    sector_names: dict[str, str] = {}
    sector_holdings: dict[str, set[str]] = defaultdict(set)
    missing_sector_names: set[str] = set()
    missing_sector_value = ZERO
    total_value = Decimal(str(portfolio.totals.current_value))

    for holding in request.holdings:
        value = holding.quantity * holding.current_price
        if _key(holding.asset_type) == "stock":
            symbol = _key(holding.symbol) or _key(holding.asset_name)
            stock_values[symbol] += value
            stock_names[symbol].append(holding.asset_name)

            if not _key(holding.sector):
                missing_sector_names.add(holding.asset_name)
                missing_sector_value += value
            else:
                sector_key = _key(holding.sector)
                sector_values[sector_key] += value
                sector_names.setdefault(sector_key, holding.sector.strip())
                sector_holdings[sector_key].add(holding.asset_name)

    if missing_sector_names:
        names = sorted(missing_sector_names, key=str.casefold)
        weight = missing_sector_value / total_value * 100 if total_value else ZERO
        count = "1 share has" if len(names) == 1 else f"{len(names)} shares have"
        findings.append(
            _finding(
                "missing_sector",
                "informational",
                "Sector check is incomplete",
                f"{count} no sector ({weight:.2f}% of the portfolio), so the sector check left them out. No points were taken off for this.",
                related=names,
            )
        )

    stock_limit = request.thresholds.single_stock_concentration_percentage
    for symbol, value in stock_values.items():
        weight = value / total_value * 100 if total_value else ZERO
        if weight > stock_limit:
            names = sorted(set(stock_names[symbol]), key=str.casefold)
            findings.append(
                _finding(
                    "single_stock_concentration",
                    "high",
                    "Single stock concentration",
                    f"{', '.join(names)} represent {weight:.2f}% of the portfolio, above the {stock_limit}% threshold.",
                    actual=weight,
                    threshold=stock_limit,
                    related=names,
                )
            )

    sector_limit = request.thresholds.sector_concentration_percentage
    for sector, value in sector_values.items():
        weight = value / total_value * 100 if total_value else ZERO
        if weight > sector_limit:
            label = sector_names[sector]
            findings.append(
                _finding(
                    "sector_concentration",
                    "high",
                    "Sector concentration",
                    f"{label} represents {weight:.2f}% of the portfolio, above the {sector_limit}% threshold.",
                    actual=weight,
                    threshold=sector_limit,
                    related=sorted(sector_holdings[sector], key=str.casefold),
                )
            )


def _add_allocation_findings(
    request: DiagnosisRequest,
    portfolio: PortfolioCalculationResponse,
    findings: list[DiagnosticFinding],
) -> None:
    actuals = {
        _key(allocation.name): Decimal(str(allocation.percentage))
        for allocation in portfolio.allocations.by_asset_type
    }
    labels = {
        _key(allocation.name): _label(allocation.name)
        for allocation in portfolio.allocations.by_asset_type
    }
    high_deviation = request.thresholds.high_deviation_percentage_points

    for asset_type, limit in request.asset_type_limits.items():
        normalized = _key(asset_type)
        actual = actuals.get(normalized, ZERO)
        excess = actual - limit
        if excess > ZERO:
            findings.append(
                _finding(
                    "asset_type_concentration",
                    _severity_for_excess(excess, high_deviation),
                    "Asset type concentration",
                    f"{labels.get(normalized, _label(asset_type))} allocation is {actual:.2f}%, exceeding its {limit}% limit by {excess:.2f} percentage points.",
                    actual=actual,
                    threshold=limit,
                    related=[labels.get(normalized, _label(asset_type))],
                )
            )

    tolerance = request.thresholds.allocation_tolerance_percentage_points
    for asset_type, target in request.target_allocations.items():
        normalized = _key(asset_type)
        actual = actuals.get(normalized, ZERO)
        deviation = abs(actual - target)
        if deviation > tolerance:
            findings.append(
                _finding(
                    "allocation_imbalance",
                    _severity_for_excess(deviation, high_deviation),
                    "Allocation differs from target",
                    f"{labels.get(normalized, _label(asset_type))} allocation is {actual:.2f}% versus a {target}% target, a {deviation:.2f} percentage point difference.",
                    actual=actual,
                    threshold=target,
                    related=[labels.get(normalized, _label(asset_type))],
                )
            )


def _add_return_findings(
    request: DiagnosisRequest,
    portfolio: PortfolioCalculationResponse,
    findings: list[DiagnosticFinding],
) -> None:
    for source, result in zip(request.holdings, portfolio.holdings):
        if result.return_percentage is not None and result.return_percentage < 0:
            findings.append(
                _finding(
                    "negative_return",
                    "informational",
                    "Holding has a negative return",
                    f"{source.asset_name} is down {abs(result.return_percentage):.2f}% from its purchase price.",
                    actual=Decimal(str(result.return_percentage)),
                    threshold=ZERO,
                    related=[source.asset_name],
                )
            )


def _add_fund_overlap_findings(
    request: DiagnosisRequest,
    findings: list[DiagnosticFinding],
) -> None:
    held_funds = {
        _key(holding.asset_name)
        for holding in request.holdings
        if _key(holding.asset_type) == "mutual_fund"
    }
    constituents: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    fund_labels: dict[str, str] = {}

    for item in request.fund_holdings:
        fund_key = _key(item.fund_name)
        if fund_key not in held_funds:
            continue
        fund_labels.setdefault(fund_key, item.fund_name.strip())
        constituents[fund_key][_key(item.stock_symbol)] += item.weight_percentage

    funds = sorted(constituents)
    overlap_limit = request.thresholds.duplicate_fund_overlap_percentage
    for left_index, left in enumerate(funds):
        for right in funds[left_index + 1:]:
            common_symbols = constituents[left].keys() & constituents[right].keys()
            overlap = sum(
                (min(constituents[left][symbol], constituents[right][symbol]) for symbol in common_symbols),
                ZERO,
            )
            if overlap >= overlap_limit:
                left_name = fund_labels[left]
                right_name = fund_labels[right]
                findings.append(
                    _finding(
                        "duplicate_funds",
                        "medium",
                        "Mutual funds have overlapping holdings",
                        f"{left_name} and {right_name} share {overlap:.2f}% weighted exposure to the same underlying stocks.",
                        actual=overlap,
                        threshold=overlap_limit,
                        related=[left_name, right_name],
                    )
                )


def calculate_health_score(findings: list[DiagnosticFinding]) -> int:
    deductions = sum(DEDUCTIONS[finding.severity] for finding in findings)
    return max(0, min(100, 100 - deductions))


def diagnose_portfolio(request: DiagnosisRequest) -> DiagnosisResponse:
    portfolio = calculate_portfolio(request.holdings)
    findings: list[DiagnosticFinding] = []

    _add_concentration_findings(request, portfolio, findings)
    _add_allocation_findings(request, portfolio, findings)
    _add_return_findings(request, portfolio, findings)
    _add_fund_overlap_findings(request, findings)

    return DiagnosisResponse(
        portfolio=portfolio,
        health_score=calculate_health_score(findings),
        findings=findings,
    )
