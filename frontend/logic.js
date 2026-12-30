(function exposeLogic(global) {
  const SEVERITY_ORDER = ["high", "medium", "low", "informational"];
  const MAX_AI_HOLDINGS = 200;

  /** Turn the target boxes into percentages. All blank means "do not compare". */
  function readTargets(entries) {
    if (entries.every(([, text]) => text.trim() === "")) return {};
    const targets = {};
    let total = 0;
    for (const [type, text] of entries) {
      const percentage = text.trim() === "" ? 0 : Number(text);
      if (!Number.isFinite(percentage) || percentage < 0 || percentage > 100) {
        throw new Error("Each target must be a number from 0 to 100.");
      }
      targets[type] = percentage;
      total += percentage;
    }
    if (Math.abs(total - 100) > 0.01) {
      throw new Error(`Your targets add up to ${Number(total.toFixed(2))}%. They must add up to 100%, or all be blank.`);
    }
    return targets;
  }

  const COMMON_SECTORS = [
    "Automobile", "Banking", "Capital Goods", "Cement", "Chemicals", "Consumer Goods", "Energy", "Financial Services",
    "Healthcare", "Information Technology", "Infrastructure", "Media", "Metals", "Power", "Real Estate", "Retail", "Telecom", "Textiles",
  ];

  /** The sector names to offer: the common ones plus any others the shares already use. */
  function sectorOptions(holdings) {
    const options = new Map();
    for (const name of [...sharesForSectors(holdings).map(({ holding }) => (holding.sector || "").trim()), ...COMMON_SECTORS]) {
      if (name && !options.has(name.toLowerCase())) options.set(name.toLowerCase(), name);
    }
    return [...options.values()].sort((a, b) => a.localeCompare(b));
  }

  /** Shares only, with their place in the list. Missing sectors come first, then the largest. */
  function sharesForSectors(holdings) {
    const missing = (holding) => !(holding.sector || "").trim();
    const value = (holding) => Number(holding.quantity) * Number(holding.current_price);
    return holdings
      .map((holding, index) => ({ holding, index, missing: missing(holding) }))
      .filter(({ holding }) => holding.asset_type.trim().toLowerCase() === "stock")
      .sort((a, b) => b.missing - a.missing || value(b.holding) - value(a.holding));
  }

  /** Keep a large portfolio within the AI service's limits: most serious findings and largest holdings first. */
  function buildAIContext(diagnosis, maxFindings) {
    const findings = [...diagnosis.findings]
      .sort((a, b) => SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity))
      .slice(0, maxFindings);
    const holdings = [...diagnosis.portfolio.holdings]
      .sort((a, b) => b.current_value - a.current_value)
      .slice(0, MAX_AI_HOLDINGS);
    return {
      portfolio: { ...diagnosis.portfolio, holdings },
      health_score: diagnosis.health_score,
      findings,
      omitted_holdings: diagnosis.portfolio.holdings.length - holdings.length,
      omitted_findings: diagnosis.findings.length - findings.length,
    };
  }

  const api = { readTargets, buildAIContext, sectorOptions, sharesForSectors };
  Object.assign(global, api);
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window === "undefined" ? globalThis : window);
