# Portfolio Doctor dashboard

This is a static frontend for the analytics service. It accepts a normalized holdings CSV or the portfolio transaction workbook format described below.

CSV files use these columns:

```text
asset_name,asset_type,symbol,sector,quantity,purchase_price,current_price
```

## Run locally

Start the analytics API from `backend/analytics-service` after installing its `requirements.txt`:

```powershell
uvicorn app.main:app --reload --port 8001
```

Start the AI API from `backend/ai-service` after installing its `requirements.txt`. For a local run, create that directory's `.env` from `.env.example` and set `OPENAI_API_KEY`:

```powershell
uvicorn app.main:app --reload --port 8002
```

The AI service also has a Compose Dockerfile. For a container run, set `OPENAI_API_KEY` in the project root `.env` and run `docker compose up ai-service`; Compose passes the key into the service environment, and the service image excludes local `.env` files.

From the project root, serve the dashboard on the allowed local origin:

```powershell
python -m http.server 5173 --directory frontend
```

Open `http://localhost:5173`. Use **Load demo portfolio** to see the sample results, or upload a file and run diagnosis. The dashboard sends holdings to `POST /api/analytics/diagnose`; mutual fund overlap details are included with the built-in demo data. After diagnosis, **Generate explanation** and **Portfolio Q&A** call the AI service. The API key stays on the server and is never sent to the browser.

## Excel transaction workbook

Upload `.xlsx` files with `Stock`, `MF`, `Gold`, or `Liquid Funds` tabs. The importer uses the `Company Name` or `MF Name`, `Type`, `Quantity`, `Average Buy Price` or `Avg Buy NAV`, `Invested Value`, and `CMP` or `Current NAV` columns. It groups transactions into open positions, applies buys and SIPs as added shares, and adds bonus and split shares. Each sale removes shares at their average cost at that time, so buying again after selling everything starts a new cost.

Add an optional `Date` column (also accepted: `Transaction Date`, `Trade Date`, `Purchase Date` or `Buy Date`) so that transactions are put in the right order. Text dates must be day first or `YYYY-MM-DD`. Without dates, rows are read from top to bottom, or from bottom to top if a sale would otherwise come before its purchase.

Fully sold positions are excluded. It ignores `Combined Report` to avoid double-counting the individual tabs and ignores `Dividend` because it is not an open holding. Review the generated holding preview and import notes before running diagnosis. This cost basis is for portfolio summary, not tax-lot accounting.

Add an optional `Sector` (or `Industry`) column to the `Stock` tab to include sectors. The importer does not guess them. Shares without a sector are left out of the sector check, which does not change the score; you can set them under **Choose sectors for your shares** and run the diagnosis again. [sample-portfolio.xlsx](sample-portfolio.xlsx) shows the format with made-up companies and prices. Workbook upload is limited to 20 MB.

The analytics and AI APIs allow browser requests from `localhost:5173` and `127.0.0.1:5173`. If you serve the page on another origin, add that origin to both services' CORS configuration. AI explanations and answers use only the submitted diagnosis; they do not use live prices or external market data.

## Focused validation

Run these checks after installing each service's `requirements.txt`:

```powershell
node --test frontend/csv.test.js frontend/logic.test.js
Set-Location backend/analytics-service
python -m pytest -q -p no:cacheprovider tests
Set-Location ../ai-service
python -m pytest -q -p no:cacheprovider tests
Set-Location ../..
```

The checks cover CSV parsing and validation, portfolio calculations, workbook upload errors, and AI response validation without calling an external AI provider.
