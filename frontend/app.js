const SAMPLE_HOLDINGS = [
  { asset_name: "Reliance Industries", asset_type: "stock", symbol: "RELIANCE", sector: "Energy", quantity: 200, purchase_price: 2400, current_price: 2800 },
  { asset_name: "ONGC", asset_type: "stock", symbol: "ONGC", sector: "Energy", quantity: 1000, purchase_price: 250, current_price: 400 },
  { asset_name: "Tata Consultancy Services", asset_type: "stock", symbol: "TCS", sector: "Information Technology", quantity: 80, purchase_price: 3400, current_price: 3800 },
  { asset_name: "Infosys", asset_type: "stock", symbol: "INFY", sector: "Information Technology", quantity: 100, purchase_price: 1650, current_price: 1500 },
  { asset_name: "HDFC Bank", asset_type: "stock", symbol: "HDFCBANK", sector: "Banking", quantity: 100, purchase_price: 1450, current_price: 1700 },
  { asset_name: "State Bank of India", asset_type: "stock", symbol: "SBIN", sector: "Banking", quantity: 200, purchase_price: 720, current_price: 800 },
  { asset_name: "Nifty 50 Fund", asset_type: "mutual_fund", symbol: "NIFTY50", sector: "Index", quantity: 1200, purchase_price: 245, current_price: 220 },
  { asset_name: "Flexi Cap Fund", asset_type: "mutual_fund", symbol: "FLEXICAP", sector: "Diversified", quantity: 1800, purchase_price: 155, current_price: 180 },
  { asset_name: "Gold ETF", asset_type: "gold", symbol: "GOLD", sector: "Gold", quantity: 1000, purchase_price: 55, current_price: 65 },
  { asset_name: "Fixed Deposit", asset_type: "fixed_deposit", symbol: "FD", sector: "Banking", quantity: 1, purchase_price: 100000, current_price: 108000 },
];

const SAMPLE_FUND_HOLDINGS = [
  { fund_name: "Nifty 50 Fund", stock_symbol: "RELIANCE", stock_name: "Reliance Industries", weight_percentage: 8 },
  { fund_name: "Nifty 50 Fund", stock_symbol: "HDFCBANK", stock_name: "HDFC Bank", weight_percentage: 7 },
  { fund_name: "Nifty 50 Fund", stock_symbol: "INFY", stock_name: "Infosys", weight_percentage: 6 },
  { fund_name: "Nifty 50 Fund", stock_symbol: "TCS", stock_name: "Tata Consultancy Services", weight_percentage: 5 },
  { fund_name: "Flexi Cap Fund", stock_symbol: "RELIANCE", stock_name: "Reliance Industries", weight_percentage: 10 },
  { fund_name: "Flexi Cap Fund", stock_symbol: "HDFCBANK", stock_name: "HDFC Bank", weight_percentage: 8 },
  { fund_name: "Flexi Cap Fund", stock_symbol: "INFY", stock_name: "Infosys", weight_percentage: 7 },
  { fund_name: "Flexi Cap Fund", stock_symbol: "TCS", stock_name: "Tata Consultancy Services", weight_percentage: 5 },
];

const $ = (id) => document.getElementById(id);
const HOSTED = Boolean(window.PORTFOLIO_DOCTOR?.hosted);
const MAX_HOSTED_BYTES = 4 * 1024 * 1024;
const DEMO_TARGETS = { stock: 60, mutual_fund: 25, gold: 5, fixed_deposit: 10 };
const ASSET_TYPES = ["stock", "mutual_fund", "gold", "liquid_fund", "fixed_deposit"];
const MAX_REPORT_FINDINGS = 20;
const MAX_QUESTION_FINDINGS = 100;
const PALETTE = ["#42886f", "#86b694", "#d3a64d", "#8598bd", "#d17e69", "#9f8bc3", "#6f9bb0"];
const state = { holdings: [], fundHoldings: [], diagnosis: null, portfolioName: "", chatHistory: [], demoTargets: false, run: 0 };
const ANALYZE_LABEL = $("analyzeButton").innerHTML;
const currency = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
const number = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });

const money = (value) => currency.format(value ?? 0);
const signedMoney = (value) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${money(Math.abs(value ?? 0))}`;
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);

function showNotice(message, isError = false) {
  const notice = $("notice");
  notice.textContent = message;
  notice.classList.toggle("error", isError);
  notice.hidden = false;
}

function clearNotice() {
  $("notice").hidden = true;
  $("notice").classList.remove("error");
}

function targetEntries() {
  return [...document.querySelectorAll("#targetFields input")].map((input) => [input.dataset.type, input.value]);
}

function updateTargetStatus() {
  try {
    const count = Object.keys(window.readTargets(targetEntries())).length;
    $("targetStatus").textContent = !count ? "· Off" : state.demoTargets ? "· On, using demo targets" : "· On";
  } catch {
    $("targetStatus").textContent = "· Needs fixing";
  }
}

function renderTargets(holdings, targets) {
  const types = [...new Set([...ASSET_TYPES, ...holdings.map((holding) => holding.asset_type.trim().toLowerCase())])];
  $("targetFields").innerHTML = types.map((type) => `
    <label>${escapeHtml(labelFor(type))}<span><input type="number" min="0" max="100" step="any" inputmode="decimal" data-type="${escapeHtml(type)}" value="${targets[type] ?? ""}" />%</span></label>`).join("");
  $("targetSettings").hidden = false;
  updateTargetStatus();
}

function targetsChanged() {
  state.demoTargets = false;
  updateTargetStatus();
  if (state.diagnosis) showNotice("Your targets changed. Run diagnosis again to update the score.");
}

function updateSectorStatus() {
  const missing = window.sharesForSectors(state.holdings).filter((share) => share.missing).length;
  $("sectorStatus").textContent = missing ? `· ${missing} without a sector` : "· All set";
}

function renderSectors() {
  const shares = window.sharesForSectors(state.holdings);
  const options = window.sectorOptions(state.holdings);
  $("sectorSettings").hidden = shares.length === 0;
  $("sectorSettings").open = false;
  $("sectorFields").innerHTML = shares.map(({ holding, index }) => {
    const current = (holding.sector || "").trim().toLowerCase();
    return `<label>${escapeHtml(holding.asset_name)}<select data-index="${index}"><option value="">Not set</option>${options.map((name) =>
      `<option${name.toLowerCase() === current ? " selected" : ""}>${escapeHtml(name)}</option>`).join("")}</select></label>`;
  }).join("");
  updateSectorStatus();
}

function sectorChanged(event) {
  const holding = state.holdings[Number(event.target.dataset.index)];
  if (!holding) return;
  holding.sector = event.target.value || null;
  updateSectorStatus();
  if (state.diagnosis) showNotice("Your sectors changed. Run diagnosis again to update the score.");
}

function setAnalyzing(busy) {
  const button = $("analyzeButton");
  button.disabled = busy;
  button.toggleAttribute("aria-busy", busy);
  button.innerHTML = busy ? '<span class="button-sparkle">◌</span> Analyzing…' : ANALYZE_LABEL;
}

function setPortfolio(holdings, name, fundHoldings = [], notes = [], demoTargets = null) {
  // Demo targets never carry over to someone's own file. Targets they typed do.
  const kept = state.demoTargets ? {} : Object.fromEntries(targetEntries().filter(([, text]) => text.trim() !== ""));
  state.demoTargets = Boolean(demoTargets);
  renderTargets(holdings, demoTargets ?? kept);
  state.run += 1; // Ignore a diagnosis still running for the previous portfolio
  state.holdings = holdings.map((holding) => ({ ...holding }));
  renderSectors();
  state.fundHoldings = fundHoldings;
  state.portfolioName = name;
  state.diagnosis = null;
  state.chatHistory = [];
  $("portfolioContext").hidden = false;
  $("portfolioLabel").textContent = name;
  $("holdingCount").textContent = `${holdings.length} holding${holdings.length === 1 ? "" : "s"}`;
  $("importNotes").hidden = notes.length === 0;
  $("importNotes").innerHTML = notes.map((note) => `<li>${escapeHtml(note)}</li>`).join("");
  setAnalyzing(false);
  clearNotice();
  resetDashboard();
  resetAI();
  renderHoldingsPreview(holdings);
  showNotice(`${name} is ready. Review the holding preview, then run diagnosis.`);
}

function resetDashboard() {
  $("currentValue").textContent = "—";
  $("totalInvested").textContent = "—";
  $("gainLoss").textContent = "—";
  $("returnPercentage").textContent = "—";
  $("currentValueCaption").textContent = "Run diagnosis to calculate portfolio value";
  $("gainLossCaption").textContent = "Unrealized portfolio change";
  $("allocationContent").hidden = true;
  $("allocationEmpty").hidden = false;
  $("sectorAllocation").innerHTML = '<div class="muted-empty">Sector allocation will appear here.</div>';
  $("scoreContent").hidden = true;
  $("scoreEmpty").hidden = false;
  $("findingsList").hidden = true;
  $("findingsEmpty").hidden = false;
  $("holdingsBody").innerHTML = '<tr><td colspan="7" class="table-empty">Run diagnosis to calculate each holding.</td></tr>';
  $("tableCount").textContent = "0";
  $("tableNote").textContent = "Preview required";
  $("findingCount").textContent = "0";
}

function renderHoldingsPreview(holdings) {
  $("tableCount").textContent = String(holdings.length);
  $("tableNote").textContent = "Preview · run diagnosis to confirm";
  $("holdingsBody").innerHTML = holdings.map((holding) => {
    const quantity = Number(holding.quantity);
    const purchasePrice = Number(holding.purchase_price);
    const currentPrice = Number(holding.current_price);
    const invested = quantity * purchasePrice;
    const currentValue = quantity * currentPrice;
    const change = currentValue - invested;
    const returnPercentage = purchasePrice > 0 ? ((currentPrice - purchasePrice) / purchasePrice) * 100 : null;
    const changeClass = change > 0 ? "positive" : change < 0 ? "negative" : "neutral";
    const returnClass = returnPercentage == null ? "neutral" : returnPercentage > 0 ? "positive" : returnPercentage < 0 ? "negative" : "neutral";
    const initials = escapeHtml((holding.asset_name.match(/[A-Za-z0-9]/g) || []).slice(0, 2).join("").toUpperCase());
    const returnText = returnPercentage == null ? "n.a." : `${returnPercentage > 0 ? "+" : ""}${number.format(returnPercentage)}%`;
    return `<tr>
      <td><div class="asset-cell"><span class="asset-avatar">${initials}</span><span><span class="asset-name">${escapeHtml(holding.asset_name)}</span><span class="asset-symbol">${escapeHtml(holding.symbol)}</span></span></div></td>
      <td><span class="type-tag">${escapeHtml(labelFor(holding.asset_type))}</span></td>
      <td>${number.format(quantity)}</td><td>${money(invested)}</td><td>${money(currentValue)}</td>
      <td class="${changeClass}">${signedMoney(change)}</td><td class="${returnClass}">${returnText}</td>
    </tr>`;
  }).join("");
}

function resetAI() {
  $("aiReportButton").disabled = true;
  $("askInput").disabled = true;
  $("askButton").disabled = true;
  $("aiReportEmpty").hidden = false;
  $("aiReportLoading").hidden = true;
  $("aiReportContent").hidden = true;
  $("aiReportEmpty").textContent = "Run a diagnosis first, then generate a summary and explanations grounded in its findings.";
  $("chatMessages").innerHTML = '<div class="chat-intro">Ask about your calculated totals, holdings, allocation, score, or findings.</div>';
}

function svgDonut(allocations) {
  const circumference = 2 * Math.PI * 43;
  let offset = 0;
  const segments = allocations.map((allocation, index) => {
    const length = circumference * (allocation.percentage / 100);
    const segment = `<circle class="donut-segment" cx="60" cy="60" r="43" stroke="${PALETTE[index % PALETTE.length]}" stroke-dasharray="${length} ${circumference - length}" stroke-dashoffset="${-offset}" />`;
    offset += length;
    return segment;
  });
  return `<circle class="donut-track" cx="60" cy="60" r="43" />${segments.join("")}`;
}

function renderAllocations(allocationData, currentValue) {
  const assets = allocationData.by_asset_type;
  $("allocationEmpty").hidden = true;
  $("allocationContent").hidden = false;
  $("allocationDonut").innerHTML = svgDonut(assets);
  $("donutTotal").textContent = money(currentValue);
  $("assetLegend").innerHTML = assets.map((item, index) => `
    <div class="legend-row">
      <span class="legend-swatch" style="background:${PALETTE[index % PALETTE.length]}"></span>
      <span class="legend-name">${escapeHtml(labelFor(item.name))}</span>
      <span class="legend-value">${number.format(item.percentage)}%<span>${money(item.current_value)}</span></span>
    </div>`).join("") || '<div class="muted-empty">No asset allocation data.</div>';

  const sectors = allocationData.by_sector.map((item) => (item.name === "Unspecified" ? { ...item, name: "No sector given" } : item));
  const visibleSectors = sectors.slice(0, 5);
  $("sectorAllocation").innerHTML = visibleSectors.length ? visibleSectors.map((item) => `
    <div class="sector-row" title="${escapeHtml(item.name)}: ${number.format(item.percentage)}%">
      <span class="sector-name">${escapeHtml(item.name)}</span>
      <span class="sector-track"><span class="sector-fill" style="display:block;width:${Math.min(item.percentage, 100)}%"></span></span>
      <span class="sector-pct">${number.format(item.percentage)}%</span>
    </div>`).join("") : '<div class="muted-empty">No sector data provided.</div>';
}

function labelFor(value) {
  return value.replaceAll("_", " ").replace(/\b\w/g, (char) => char.toUpperCase());
}

function renderHoldings(holdings) {
  $("tableCount").textContent = String(holdings.length);
  $("tableNote").textContent = "Calculated results";
  $("holdingsBody").innerHTML = holdings.map((holding) => {
    const changeClass = holding.gain_loss > 0 ? "positive" : holding.gain_loss < 0 ? "negative" : "neutral";
    const returnClass = holding.return_percentage == null ? "neutral" : holding.return_percentage > 0 ? "positive" : holding.return_percentage < 0 ? "negative" : "neutral";
    const returnText = holding.return_percentage == null ? "n.a." : `${holding.return_percentage > 0 ? "+" : ""}${number.format(holding.return_percentage)}%`;
    const initials = escapeHtml((holding.asset_name.match(/[A-Za-z0-9]/g) || []).slice(0, 2).join("").toUpperCase());
    return `<tr>
      <td><div class="asset-cell"><span class="asset-avatar">${initials}</span><span><span class="asset-name">${escapeHtml(holding.asset_name)}</span><span class="asset-symbol">${escapeHtml(holding.symbol)}</span></span></div></td>
      <td><span class="type-tag">${escapeHtml(labelFor(holding.asset_type))}</span></td>
      <td>${number.format(holding.quantity)}</td><td>${money(holding.invested_amount)}</td><td>${money(holding.current_value)}</td>
      <td class="${changeClass}">${signedMoney(holding.gain_loss)}</td><td class="${returnClass}">${returnText}</td>
    </tr>`;
  }).join("");
}

function scoreText(score) {
  if (score >= 80) return ["Looking steady", "Few rule based flags were triggered for this portfolio."];
  if (score >= 60) return ["Some areas to review", "A few portfolio exposures or data points deserve a closer look."];
  if (score >= 40) return ["Several areas to review", "Multiple rule based findings affected this score."];
  return ["Needs attention", "Several significant rule based findings affected this score."];
}

function renderScore(score, findings) {
  $("scoreEmpty").hidden = true;
  $("scoreContent").hidden = false;
  $("healthScore").textContent = String(score);
  $("scoreRing").style.setProperty("--score-angle", `${score * 3.6}deg`);
  const [label, description] = scoreText(score);
  $("scoreLabel").textContent = label;
  $("scoreDescription").textContent = description;
  const count = (severity) => findings.filter((finding) => finding.severity === severity).length;
  $("highCount").textContent = String(count("high"));
  $("mediumCount").textContent = String(count("medium"));
  $("infoCount").textContent = String(count("informational"));
  const incomplete = findings.find((finding) => finding.rule === "missing_sector");
  $("sectorNote").hidden = !incomplete;
  $("sectorNoteText").textContent = incomplete ? `This score is incomplete. ${incomplete.description}` : "";
}

function renderFindings(findings) {
  $("findingCount").textContent = String(findings.length);
  if (!findings.length) {
    $("findingsList").hidden = true;
    $("findingsEmpty").hidden = false;
    $("findingsEmpty").innerHTML = '<span class="empty-sparkle">✓</span><strong>No findings triggered</strong><p>The submitted holdings are within the configured diagnostic rules.</p>';
    return;
  }
  $("findingsEmpty").hidden = true;
  $("findingsList").hidden = false;
  $("findingsList").innerHTML = findings.map((finding) => {
    const severity = escapeHtml(finding.severity);
    const stat = finding.actual_percentage == null ? "" : `<div class="finding-stat">${number.format(finding.actual_percentage)}%${finding.threshold_percentage == null ? "" : ` · threshold ${number.format(finding.threshold_percentage)}%`}</div>`;
    return `<article class="finding-card severity-${severity}"><div class="finding-top"><strong class="finding-title">${escapeHtml(finding.title)}</strong><span class="severity-label">${severity}</span></div><p class="finding-copy">${escapeHtml(finding.description)}</p>${stat}</article>`;
  }).join("");
}

function renderDiagnosis(data) {
  const { totals } = data.portfolio;
  $("currentValue").textContent = money(totals.current_value);
  $("totalInvested").textContent = money(totals.total_invested);
  $("gainLoss").textContent = signedMoney(totals.gain_loss);
  $("gainLoss").className = `metric-value ${totals.gain_loss >= 0 ? "positive" : "negative"}`;
  $("gainLossCaption").textContent = `${totals.gain_loss >= 0 ? "Growth" : "Decline"} from purchase prices`;
  $("returnPercentage").textContent = totals.return_percentage == null ? "n.a." : `${totals.return_percentage > 0 ? "+" : ""}${number.format(totals.return_percentage)}%`;
  $("returnPercentage").className = `metric-value ${totals.return_percentage == null ? "neutral" : totals.return_percentage >= 0 ? "positive" : "negative"}`;
  $("currentValueCaption").textContent = `${data.portfolio.holdings.length} holdings · based on provided prices`;
  renderAllocations(data.portfolio.allocations, totals.current_value);
  renderHoldings(data.portfolio.holdings);
  renderScore(data.health_score, data.findings);
  renderFindings(data.findings);
  state.diagnosis = data;
  state.chatHistory = [];
  resetAI();
  $("aiReportButton").disabled = false;
  $("askInput").disabled = false;
  $("askButton").disabled = false;
  showNotice(`Diagnosis complete for ${state.portfolioName}. Findings are deterministic and use the configured thresholds.`);
}

async function postToAI(path, payload) {
  const baseUrl = $("aiUrl").value.trim().replace(/\/+$/, "");
  if (!baseUrl) throw new Error("Enter the AI service URL in API settings.");
  localStorage.setItem("portfolioDoctorAiUrl", baseUrl);
  let response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new Error("Could not reach the AI service. Check its URL and make sure it is running.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((item) => item.msg).join("; ") : data.detail;
    throw new Error(detail || `AI service returned HTTP ${response.status}.`);
  }
  return data;
}

function renderAIReport(report, omittedFindings) {
  $("aiReportScope").hidden = !omittedFindings;
  $("aiReportScope").textContent = `This explains the ${report.risk_explanations.length} most serious of ${report.risk_explanations.length + omittedFindings} findings.`;
  $("aiReportEmpty").hidden = true;
  $("aiReportLoading").hidden = true;
  $("aiReportContent").hidden = false;
  $("aiSummary").textContent = report.summary;
  $("aiRiskExplanations").innerHTML = report.risk_explanations.length
    ? report.risk_explanations.map((risk) => `<div class="ai-risk-item"><div class="ai-risk-heading"><strong>${escapeHtml(risk.title)}</strong><span class="severity-label">${escapeHtml(risk.severity)}</span></div><p>${escapeHtml(risk.explanation)}</p></div>`).join("")
    : '<div class="ai-no-risks">No configured risk findings were triggered.</div>';
  $("aiRecommendations").innerHTML = report.recommendations.map((item) => `<li>${escapeHtml(item)}</li>`).join("") || "<li>Review the portfolio periodically as your holdings change.</li>";
}

async function generateAIReport() {
  if (!state.diagnosis) return;
  const button = $("aiReportButton");
  const original = button.innerHTML;
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  button.innerHTML = '<span class="button-sparkle">◌</span> Generating…';
  $("aiReportEmpty").hidden = true;
  $("aiReportContent").hidden = true;
  $("aiReportLoading").hidden = false;
  clearNotice();
  try {
    const context = window.buildAIContext(state.diagnosis, MAX_REPORT_FINDINGS);
    const report = await postToAI("/api/ai/report", { context });
    renderAIReport(report, context.omitted_findings);
  } catch (error) {
    $("aiReportLoading").hidden = true;
    $("aiReportEmpty").textContent = error.message;
    $("aiReportEmpty").hidden = false;
    showNotice(error.message, true);
  } finally {
    button.disabled = !state.diagnosis;
    button.removeAttribute("aria-busy");
    button.innerHTML = original;
  }
}

function renderChat() {
  $("chatMessages").innerHTML = state.chatHistory.map((message) => `
    <div class="chat-message ${message.role === "user" ? "user-message" : "assistant-message"}">
      <span class="chat-avatar">${message.role === "user" ? "YOU" : "✦"}</span>
      <p>${escapeHtml(message.text)}</p>
    </div>`).join("");
  $("chatMessages").scrollTop = $("chatMessages").scrollHeight;
}

async function askPortfolioQuestion(question) {
  if (!state.diagnosis || !question.trim()) return;
  const normalizedQuestion = question.trim();
  state.chatHistory.push({ role: "user", text: normalizedQuestion });
  renderChat();
  $("askInput").value = "";
  $("askInput").disabled = true;
  $("askButton").disabled = true;
  $("askButton").setAttribute("aria-busy", "true");
  $("askButton").textContent = "…";
  try {
    const result = await postToAI("/api/ai/ask", { context: window.buildAIContext(state.diagnosis, MAX_QUESTION_FINDINGS), question: normalizedQuestion });
    state.chatHistory.push({ role: "assistant", text: result.answer });
  } catch (error) {
    state.chatHistory.push({ role: "assistant", text: error.message });
  } finally {
    renderChat();
    $("askInput").disabled = !state.diagnosis;
    $("askButton").disabled = !state.diagnosis;
    $("askButton").removeAttribute("aria-busy");
    $("askButton").textContent = "↑";
    $("askInput").focus();
  }
}

async function runDiagnosis(message) {
  if (!state.holdings.length) return;
  let targets;
  try {
    targets = window.readTargets(targetEntries());
  } catch (error) {
    $("targetSettings").open = true;
    showNotice(error.message, true);
    return;
  }
  const run = (state.run += 1);
  setAnalyzing(true);
  clearNotice();
  try {
    const baseUrl = $("apiUrl").value.trim().replace(/\/+$/, "");
    if (!baseUrl) throw new Error("Enter the analytics service URL in API settings.");
    localStorage.setItem("portfolioDoctorApiUrl", baseUrl);
    const response = await fetch(`${baseUrl}/api/analytics/diagnose`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        holdings: state.holdings,
        target_allocations: targets,
        fund_holdings: state.fundHoldings,
      }),
    });
    const data = await response.json().catch(() => ({}));
    if (run !== state.run) return;
    if (!response.ok) {
      const detail = Array.isArray(data.detail) ? data.detail.map((item) => item.msg).join("; ") : data.detail;
      throw new Error(detail || `Analytics service returned HTTP ${response.status}.`);
    }
    renderDiagnosis(data);
    if (message) showNotice(message);
  } catch (error) {
    if (run !== state.run) return;
    showNotice(HOSTED ? `Diagnosis did not finish. ${error.message}` : `${error.message} Start the analytics service and check the API URL if needed.`, true);
  } finally {
    if (run === state.run) setAnalyzing(false);
  }
}

function showDemo() {
  setPortfolio(SAMPLE_HOLDINGS, "Demo portfolio · approx. ₹25 lakh", SAMPLE_FUND_HOLDINGS, [], DEMO_TARGETS);
  return runDiagnosis("These are the results for a demo portfolio with example prices. Upload a CSV or Excel file to check another one.");
}

$("demoButton").addEventListener("click", showDemo);
$("uploadButton").addEventListener("click", () => $("csvFile").click());
$("csvFile").addEventListener("change", async (event) => {
  const file = event.target.files?.[0];
  if (!file) return;
  try {
    if (HOSTED && file.size > MAX_HOSTED_BYTES) throw new Error("This file is over the 4 MB limit for the public demo.");
    if (file.name.toLowerCase().endsWith(".csv")) {
      const holdings = window.parsePortfolioCsv(await file.text());
      setPortfolio(holdings, file.name, []);
    } else if (file.name.toLowerCase().endsWith(".xlsx")) {
      const baseUrl = $("apiUrl").value.trim().replace(/\/+$/, "");
      if (!baseUrl) throw new Error("Enter the analytics service URL in API settings.");
      const button = $("uploadButton");
      const original = button.innerHTML;
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
      button.textContent = "Importing workbook…";
      showNotice("Reading the supported asset tabs and preparing a review preview.");
      try {
        let response;
        try {
          response = await fetch(`${baseUrl}/api/analytics/import-workbook`, {
            method: "POST",
            headers: {
              "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
              "X-Filename": encodeURIComponent(file.name),
            },
            body: file,
          });
        } catch {
          throw new Error(HOSTED ? "Could not reach the server. Check your connection and try again." : "Could not reach the analytics service. Check its URL and make sure it is running.");
        }
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.detail || `Analytics service returned HTTP ${response.status}.`);
        localStorage.setItem("portfolioDoctorApiUrl", baseUrl);
        setPortfolio(data.holdings, file.name, [], data.notes || []);
        showNotice(`Imported ${data.transaction_rows} transactions into ${data.open_positions} open positions. Review the preview before running diagnosis.`);
      } finally {
        button.disabled = false;
        button.removeAttribute("aria-busy");
        button.innerHTML = original;
      }
    } else {
      throw new Error("Choose a .csv or .xlsx portfolio file.");
    }
  } catch (error) {
    showNotice(error.message, true);
  } finally {
    event.target.value = "";
  }
});
$("analyzeButton").addEventListener("click", () => runDiagnosis());
$("sectorFields").addEventListener("change", sectorChanged);
$("openSectors").addEventListener("click", () => {
  $("sectorSettings").open = true;
  $("sectorSettings").scrollIntoView({ block: "center" });
  $("sectorFields").querySelector("select")?.focus({ preventScroll: true });
});
$("targetFields").addEventListener("input", targetsChanged);
$("clearTargets").addEventListener("click", () => {
  document.querySelectorAll("#targetFields input").forEach((input) => { input.value = ""; });
  targetsChanged();
});
$("aiReportButton").addEventListener("click", generateAIReport);
$("askForm").addEventListener("submit", (event) => {
  event.preventDefault();
  askPortfolioQuestion($("askInput").value);
});
document.querySelectorAll(".question-chip").forEach((button) => {
  button.addEventListener("click", () => askPortfolioQuestion(button.dataset.question));
});
$("saveApiUrl").addEventListener("click", () => {
  const value = $("apiUrl").value.trim().replace(/\/+$/, "");
  if (!value) return showNotice("Enter a valid analytics service URL.", true);
  $("apiUrl").value = value;
  localStorage.setItem("portfolioDoctorApiUrl", value);
  $("apiSettings").open = false;
  showNotice("Analytics service URL saved in this browser.");
});
$("saveAiUrl").addEventListener("click", () => {
  const value = $("aiUrl").value.trim().replace(/\/+$/, "");
  if (!value) return showNotice("Enter a valid AI service URL.", true);
  $("aiUrl").value = value;
  localStorage.setItem("portfolioDoctorAiUrl", value);
  $("apiSettings").open = false;
  showNotice("AI service URL saved in this browser.");
});

const savedUrl = localStorage.getItem("portfolioDoctorApiUrl");
if (savedUrl) $("apiUrl").value = savedUrl;
const savedAiUrl = localStorage.getItem("portfolioDoctorAiUrl");
if (savedAiUrl) $("aiUrl").value = savedAiUrl;

// The public demo uses its own address for calculations and has no AI service.
if (HOSTED) {
  $("apiUrl").value = window.location.origin;
  $("apiSettings").hidden = true;
  $("explain").hidden = true;
  $("privacyNote").hidden = false;
  showDemo();
}
