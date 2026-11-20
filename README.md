# AI Portfolio Doctor

A local portfolio analytics dashboard. It calculates investment value and allocation, runs deterministic concentration and return checks, then optionally asks an AI service to explain those results. The analytics and upload flows work without an AI key.

## What it does

- Imports normalized holdings from CSV and transaction workbooks from `.xlsx`.
- Shows a review preview before diagnosis.
- Calculates invested amount, current value, gain or loss, returns, and asset/sector allocations.
- Flags concentration, allocation deviations, missing stock sectors, negative returns, and mutual fund overlap when constituent data is supplied.
- Provides an optional AI summary and Q&A grounded in calculated portfolio data.
- Uses sample holdings and mutual fund constituents in **Load demo portfolio**.

Workbook import supports `Stock`, `MF`, `Gold`, and `Liquid Funds` tabs, with documented column names and transaction handling in [the dashboard guide](frontend/README.md#excel-transaction-workbook). It ignores repeated combined reports and dividends. Import uses a pooled average cost basis for portfolio summaries; it is not tax-lot accounting.

## Run locally on Windows

Use three PowerShell terminals from the project root. Python 3.12 or later and Node.js are needed for the services and CSV checks.

**Terminal 1 — analytics API**

```powershell
Set-Location backend/analytics-service
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8001
```

**Terminal 2 — optional AI API**

```powershell
Set-Location backend/ai-service
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env # add your OpenAI API key; keep this file private
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8002
```

Diagnosis does not depend on the AI service. Without a configured key, the dashboard reports that AI explanations are unavailable.

**Terminal 3 — dashboard**

```powershell
Set-Location F:/ai-portfolio-doctor
python -m http.server 5173 --directory frontend
```

Open [http://localhost:5173](http://localhost:5173). The default API addresses are `http://localhost:8001` and `http://localhost:8002`. They can be changed under **API settings**.

## Demo walkthrough

1. Click **Load demo portfolio**. The sample includes stock, mutual fund, gold, and fixed deposit holdings plus prepared fund constituent weights for the overlap check.
2. Click **Run diagnosis** to see the calculated totals, allocations, health score, and deterministic findings.
3. If the AI service has a valid key, click **Generate explanation** and ask **Which problem should I review first?** The example portfolio contains no personal workbook data.
4. To try the CSV import, upload [sample-data/portfolio_demo.csv](sample-data/portfolio_demo.csv). CSV uploads contain holdings only; the built-in demo is the path that includes fund constituent data.
5. To try workbook import, upload an `.xlsx` with supported asset tabs. Review the holdings preview and notes before running diagnosis.

The sample portfolio is worth about ₹25.05 lakh at its supplied prices. The health score is calculated from configured demo thresholds and may change if demo data or rules change; it is not an investment recommendation.

## Validation

Run the focused checks from the project root:

```powershell
node frontend/csv.test.js
Set-Location backend/analytics-service
python -m pytest -q -p no:cacheprovider tests
Set-Location ../ai-service
python -m pytest -q -p no:cacheprovider tests
Set-Location ../..
```

These cover CSV parsing and validation, calculation totals and allocations, workbook upload errors, and AI response validation with mocked provider responses. They do not call the AI provider.

## Services and scope

- `frontend/` — static HTML, CSS, and JavaScript dashboard.
- `backend/analytics-service/` — FastAPI calculations, diagnostics, and workbook import.
- `backend/ai-service/` — optional FastAPI report and portfolio Q&A endpoints.
- `backend/portfolio-service/` — separate Django scaffold; it is not required by this dashboard flow.
- `compose.yaml` — container setup for the backend services and supporting infrastructure.

Live prices, broker connections, trading, tax optimization, and historical simulations are outside this MVP.
