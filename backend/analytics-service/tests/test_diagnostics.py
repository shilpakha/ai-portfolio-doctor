from app.diagnostics import diagnose_portfolio
from app.schemas import DiagnosisRequest


def holding(name, asset_type, value, sector=None):
    return {"asset_name": name, "asset_type": asset_type, "symbol": name, "sector": sector,
            "quantity": 1, "purchase_price": value, "current_price": value}


CAUTIOUS = [holding("Alpha", "stock", 10, "Energy"), holding("Cash fund", "liquid_fund", 90)]


def test_no_targets_means_the_mix_does_not_change_the_score():
    result = diagnose_portfolio(DiagnosisRequest(holdings=CAUTIOUS))
    assert result.health_score == 100
    assert result.findings == []


def test_targets_are_compared_when_supplied():
    result = diagnose_portfolio(DiagnosisRequest(
        holdings=CAUTIOUS, target_allocations={"stock": 10, "liquid_fund": 70, "fixed_deposit": 20},
    ))
    assert [finding.rule for finding in result.findings] == ["allocation_imbalance"] * 2
    assert result.findings[1].description.startswith("Fixed deposit allocation is 0.00%")


def test_sector_finding_lists_the_holdings_in_that_sector():
    result = diagnose_portfolio(DiagnosisRequest(holdings=[
        holding("Alpha", "stock", 19, "Energy"), holding("Beta", "stock", 19, "energy"), holding("Cash", "liquid_fund", 62),
    ]))
    assert [finding.rule for finding in result.findings] == ["sector_concentration"]
    assert result.findings[0].related_holdings == ["Alpha", "Beta"]


def test_a_missing_sector_is_reported_without_changing_the_score():
    result = diagnose_portfolio(DiagnosisRequest(holdings=[
        holding("Alpha", "stock", 10), holding("Beta", "stock", 15), holding("Cash", "liquid_fund", 75),
    ]))
    assert result.health_score == 100
    [finding] = result.findings
    assert (finding.rule, finding.severity) == ("missing_sector", "informational")
    assert finding.description.startswith("2 shares have no sector (25.00% of the portfolio)")


def test_adding_the_sector_completes_the_check():
    shares = [holding(name, "stock", 19) for name in ("Alpha", "Beta")] + [holding("Cash", "liquid_fund", 62)]
    assert diagnose_portfolio(DiagnosisRequest(holdings=shares)).health_score == 100
    for share in shares[:2]:
        share["sector"] = "Energy"
    assert diagnose_portfolio(DiagnosisRequest(holdings=shares)).health_score == 85
