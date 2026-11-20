from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from .schemas import (
    Allocation,
    HoldingCalculation,
    HoldingInput,
    PortfolioAllocations,
    PortfolioCalculationResponse,
    PortfolioTotals,
)


CENT = Decimal("0.01")
ZERO = Decimal("0")


def _rounded(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _percentage(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator == ZERO:
        return ZERO
    return _rounded(numerator / denominator * Decimal("100"))


def _as_float(value: Decimal) -> float:
    return float(_rounded(value))


def _allocations(
    holdings: Iterable[HoldingInput],
    group_by: str,
    total_value: Decimal,
) -> list[Allocation]:
    grouped: dict[str, Decimal] = defaultdict(lambda: ZERO)
    display_names: dict[str, str] = {}

    for holding in holdings:
        raw_name = getattr(holding, group_by)
        name = (raw_name or "Unspecified").strip() or "Unspecified"
        normalized_name = name.casefold()
        display_names.setdefault(normalized_name, name)
        grouped[normalized_name] += holding.quantity * holding.current_price

    rows = [
        Allocation(
            name=display_names[key],
            current_value=_as_float(value),
            percentage=_as_float(_percentage(value, total_value)),
        )
        for key, value in grouped.items()
    ]
    return sorted(rows, key=lambda row: (-row.current_value, row.name.casefold()))


def calculate_portfolio(
    holdings: list[HoldingInput],
) -> PortfolioCalculationResponse:
    """Calculate portfolio totals, holding returns, and current-value allocations."""
    invested_total = sum(
        (holding.quantity * holding.purchase_price for holding in holdings), ZERO
    )
    current_total = sum(
        (holding.quantity * holding.current_price for holding in holdings), ZERO
    )
    gain_loss_total = current_total - invested_total

    holding_rows = [
        HoldingCalculation(
            asset_name=holding.asset_name,
            asset_type=holding.asset_type,
            symbol=holding.symbol,
            sector=holding.sector,
            quantity=float(holding.quantity),
            purchase_price=float(holding.purchase_price),
            current_price=float(holding.current_price),
            invested_amount=_as_float(holding.quantity * holding.purchase_price),
            current_value=_as_float(holding.quantity * holding.current_price),
            gain_loss=_as_float(
                holding.quantity * (holding.current_price - holding.purchase_price)
            ),
            return_percentage=(
                _as_float(
                    _percentage(
                        holding.current_price - holding.purchase_price,
                        holding.purchase_price,
                    )
                )
                if holding.purchase_price > ZERO
                else None
            ),
            portfolio_weight_percentage=_as_float(
                _percentage(holding.quantity * holding.current_price, current_total)
            ),
        )
        for holding in holdings
    ]

    return PortfolioCalculationResponse(
        totals=PortfolioTotals(
            total_invested=_as_float(invested_total),
            current_value=_as_float(current_total),
            gain_loss=_as_float(gain_loss_total),
            return_percentage=(
                _as_float(_percentage(gain_loss_total, invested_total))
                if invested_total > ZERO
                else None
            ),
        ),
        allocations=PortfolioAllocations(
            by_asset_type=_allocations(holdings, "asset_type", current_total),
            by_sector=_allocations(holdings, "sector", current_total),
        ),
        holdings=holding_rows,
    )
