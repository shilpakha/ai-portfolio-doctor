from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator


MAX_AMOUNT = Decimal("1e12")


class HoldingInput(BaseModel):
    """One portfolio position, using the planned CSV column names."""

    asset_name: str = Field(min_length=1, max_length=200)
    asset_type: str = Field(min_length=1, max_length=50)
    symbol: str = Field(min_length=1, max_length=200)
    sector: str | None = Field(default=None, max_length=100)
    quantity: Decimal = Field(gt=0, le=MAX_AMOUNT)
    purchase_price: Decimal = Field(ge=0, le=MAX_AMOUNT)
    current_price: Decimal = Field(ge=0, le=MAX_AMOUNT)


class PortfolioCalculationRequest(BaseModel):
    holdings: list[HoldingInput] = Field(min_length=1, max_length=2000)


class PortfolioTotals(BaseModel):
    total_invested: float
    current_value: float
    gain_loss: float
    return_percentage: float | None


class HoldingCalculation(BaseModel):
    asset_name: str
    asset_type: str
    symbol: str
    sector: str | None
    quantity: float
    purchase_price: float
    current_price: float
    invested_amount: float
    current_value: float
    gain_loss: float
    return_percentage: float | None
    portfolio_weight_percentage: float


class Allocation(BaseModel):
    name: str
    current_value: float
    percentage: float


class PortfolioAllocations(BaseModel):
    by_asset_type: list[Allocation]
    by_sector: list[Allocation]


class PortfolioCalculationResponse(BaseModel):
    totals: PortfolioTotals
    allocations: PortfolioAllocations
    holdings: list[HoldingCalculation]


class DiagnosticThresholds(BaseModel):
    single_stock_concentration_percentage: Decimal = Field(default=Decimal("20"), ge=0, le=100)
    sector_concentration_percentage: Decimal = Field(default=Decimal("35"), ge=0, le=100)
    allocation_tolerance_percentage_points: Decimal = Field(default=Decimal("5"), ge=0, le=100)
    high_deviation_percentage_points: Decimal = Field(default=Decimal("10"), ge=0, le=100)
    duplicate_fund_overlap_percentage: Decimal = Field(default=Decimal("25"), ge=0, le=100)


class FundHoldingInput(BaseModel):
    """Prepared mutual-fund constituent data used for deterministic overlap checks."""

    fund_name: str = Field(min_length=1)
    stock_symbol: str = Field(min_length=1)
    stock_name: str = Field(min_length=1)
    weight_percentage: Decimal = Field(gt=0, le=100)


class DiagnosisRequest(BaseModel):
    holdings: list[HoldingInput] = Field(min_length=1, max_length=2000)
    # Keys are asset_type names and values are percentages; omitted categories are not compared.
    target_allocations: dict[str, Decimal] = Field(default_factory=dict)
    # Optional per-asset-type maximums for the asset concentration rule.
    asset_type_limits: dict[str, Decimal] = Field(default_factory=dict)
    fund_holdings: list[FundHoldingInput] = Field(default_factory=list, max_length=5000)
    thresholds: DiagnosticThresholds = Field(default_factory=DiagnosticThresholds)

    @field_validator("target_allocations", "asset_type_limits")
    @classmethod
    def validate_percentage_maps(cls, values: dict[str, Decimal]) -> dict[str, Decimal]:
        for name, percentage in values.items():
            if not name.strip():
                raise ValueError("Allocation names cannot be blank")
            if percentage < 0 or percentage > 100:
                raise ValueError("Allocation percentages must be between 0 and 100")
        return values


class DiagnosticFinding(BaseModel):
    rule: str
    severity: Literal["high", "medium", "low", "informational"]
    title: str
    description: str
    actual_percentage: float | None = None
    threshold_percentage: float | None = None
    related_holdings: list[str] = Field(default_factory=list)


class DiagnosisResponse(BaseModel):
    portfolio: PortfolioCalculationResponse
    health_score: int
    findings: list[DiagnosticFinding]


class WorkbookImportResponse(BaseModel):
    holdings: list[HoldingInput]
    source_sheets: list[str]
    transaction_rows: int
    open_positions: int
    closed_positions_excluded: int
    notes: list[str]
