
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class PortfolioTotals(BaseModel):
    total_invested: float
    current_value: float
    gain_loss: float
    return_percentage: float | None


class AllocationItem(BaseModel):
    name: str
    current_value: float
    percentage: float


class PortfolioAllocations(BaseModel):
    by_asset_type: list[AllocationItem]
    by_sector: list[AllocationItem]


class PortfolioHolding(BaseModel):
    asset_name: str
    asset_type: str
    symbol: str
    sector: str | None = None
    quantity: float
    invested_amount: float
    current_value: float
    gain_loss: float
    return_percentage: float | None
    portfolio_weight_percentage: float


class PortfolioFinding(BaseModel):
    rule: str
    severity: Literal["high", "medium", "low", "informational"]
    title: str
    description: str
    actual_percentage: float | None = None
    threshold_percentage: float | None = None
    related_holdings: list[str] = Field(default_factory=list)


class PortfolioData(BaseModel):
    totals: PortfolioTotals
    allocations: PortfolioAllocations
    holdings: list[PortfolioHolding] = Field(max_length=200)


class AIContext(BaseModel):
    portfolio: PortfolioData
    health_score: int = Field(ge=0, le=100)
    findings: list[PortfolioFinding] = Field(max_length=100)
    # How many smaller items the dashboard left out of a large portfolio.
    omitted_holdings: int = Field(default=0, ge=0)
    omitted_findings: int = Field(default=0, ge=0)


class AIReportRequest(BaseModel):
    context: AIContext


class RiskExplanation(BaseModel):
    title: str
    severity: Literal["high", "medium", "low", "informational"]
    explanation: str


class AIReportResponse(BaseModel):
    summary: str
    risk_explanations: list[RiskExplanation]
    recommendations: list[str]


class AIAskRequest(BaseModel):
    context: AIContext
    question: str = Field(min_length=1, max_length=1000)

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Question cannot be blank")
        return value


class AIAskResponse(BaseModel):
    answer: str


class RiskExplanationDraft(BaseModel):
    finding_index: int = Field(ge=0)
    explanation: str


class AIReportDraft(BaseModel):
    summary: str
    risk_explanations: list[RiskExplanationDraft]
    recommendations: list[str]
