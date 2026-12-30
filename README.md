# AI Portfolio Doctor

[![Tests](https://github.com/shilpakha/ai-portfolio-doctor/actions/workflows/tests.yml/badge.svg)](https://github.com/shilpakha/ai-portfolio-doctor/actions/workflows/tests.yml)

**[Open the demo](https://ai-portfolio-doctor.vercel.app)** (without the AI explanations)

A local portfolio analytics dashboard. It calculates investment value and allocation, runs deterministic concentration and return checks, then optionally asks an AI service to explain those results. The analytics and upload flows work without an AI key.

## What it does

- Imports normalized holdings from CSV and transaction workbooks from `.xlsx`.
- Shows a review preview before diagnosis.
- Calculates invested amount, current value, gain or loss, returns, and asset/sector allocations.
- Flags concentration, allocation deviations, negative returns, and mutual fund overlap when constituent data is supplied.
- Compares the portfolio with a target mix, if you enter one.
- Lets you choose sectors for shares that have none, so the sector check covers the whole portfolio.
- Provides an optional AI summary and Q&A grounded in calculated portfolio data.
- Uses sample holdings and mutual fund constituents in **Load demo portfolio**.

Workbook import supports `Stock`, `MF`, `Gold`, and `Liquid Funds` tabs, with documented column names and transaction handling in [the dashboard guide](frontend/README.md#excel-transaction-workbook). It ignores repeated combined reports and dividends. Each sale removes shares at their average cost at that time. This suits a portfolio summary; it is not tax-lot accounting.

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

Port 5173 must be free, because the APIs accept requests only from there. Stop any other site that is using it.

```powershell
python -m http.server 5173 --directory frontend
```

Open [http://localhost:5173](http://localhost:5173). The default API addresses are `http://localhost:8001` and `http://localhost:8002`. They can be changed under **API settings**.

## Public demo version

`web.py` serves the dashboard and its calculations together, without the AI sections. Vercel runs the same file. To try it, use one terminal in the project root and open [http://localhost:8003](http://localhost:8003):

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/analytics-service/requirements.txt
.\.venv\Scripts\python -m uvicorn web:app --port 8003
```

It accepts files up to 4 MB and does not save them. Run its checks with `.\.venv\Scripts\python -m pytest -q tests`.

## Demo walkthrough

1. Click **Load demo portfolio**. The public demo does this for you. The sample includes stock, mutual fund, gold, and fixed deposit holdings plus prepared fund constituent weights for the overlap check.
2. The checks run straight away and show the calculated totals, allocations, health score, and deterministic findings.
3. If the AI service has a valid key, click **Generate explanation** and ask **Which problem should I review first?** The example portfolio contains no personal workbook data.
4. To try the CSV import, upload [sample-data/portfolio_demo.csv](sample-data/portfolio_demo.csv). CSV uploads contain holdings only; the built-in demo is the path that includes fund constituent data.
5. To try workbook import, upload [frontend/sample-portfolio.xlsx](frontend/sample-portfolio.xlsx), or your own `.xlsx` with supported asset tabs. Review the holdings preview and notes before running diagnosis.

The sample portfolio is worth about ₹25.05 lakh at its supplied prices. It also loads an example target mix, which you can change or clear under **Compare with my target mix**. Your own files start with no targets. **How the score works** on the dashboard lists every rule. The score is not an investment recommendation.

## Validation

Run the focused checks from the project root:

```powershell
node --test frontend/csv.test.js frontend/logic.test.js
Set-Location backend/analytics-service
python -m pytest -q -p no:cacheprovider tests
Set-Location ../ai-service
python -m pytest -q -p no:cacheprovider tests
Set-Location ../..
```

These cover CSV parsing and validation, target mix entry, calculation totals and allocations, cost after sales, workbook upload errors, and AI response validation with mocked provider responses. They do not call the AI provider. GitHub runs them, and the public demo checks, on every push.

## Services and scope

- `frontend/` — static HTML, CSS, and JavaScript dashboard.
- `backend/analytics-service/` — FastAPI calculations, diagnostics, and workbook import.
- `backend/ai-service/` — optional FastAPI report and portfolio Q&A endpoints.
- `compose.yaml` — container setup for the two backend services.

Live prices, broker connections, trading, tax optimization, and historical simulations are outside this MVP.

## Licence

Released under the [MIT licence](LICENSE).
