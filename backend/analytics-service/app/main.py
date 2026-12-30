
from urllib.parse import unquote

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from .calculations import calculate_portfolio
from .diagnostics import diagnose_portfolio
from .schemas import (
    DiagnosisRequest,
    DiagnosisResponse,
    PortfolioCalculationRequest,
    PortfolioCalculationResponse,
    WorkbookImportResponse,
)
from .workbook_import import MAX_WORKBOOK_BYTES, WorkbookImportError, import_portfolio_workbook

app = FastAPI(
    title="AI Portfolio Doctor - Analytics Service",
    description="Portfolio calculations and diagnostic APIs",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Filename"],
)


@app.get("/")
def root():
    return {
        "service": "analytics-service",
        "message": "Welcome to AI Portfolio Doctor Analytics API"
    }


@app.get("/health")
def health_check():
    return {
        "service": "analytics-service",
        "status": "healthy",
        "version": "1.0.0"
    }


@app.post(
    "/api/analytics/calculate",
    response_model=PortfolioCalculationResponse,
    summary="Calculate portfolio totals, returns, and allocations",
)
def calculate_analytics(
    request: PortfolioCalculationRequest,
) -> PortfolioCalculationResponse:
    return calculate_portfolio(request.holdings)


@app.post(
    "/api/analytics/diagnose",
    response_model=DiagnosisResponse,
    summary="Run deterministic portfolio diagnostics",
)
def run_diagnostics(request: DiagnosisRequest) -> DiagnosisResponse:
    return diagnose_portfolio(request)


@app.post(
    "/api/analytics/import-workbook",
    response_model=WorkbookImportResponse,
    summary="Import transactions from a portfolio workbook",
)
async def import_workbook(
    request: Request,
    x_filename: str = Header(default=""),
) -> WorkbookImportResponse:
    # Header values can't hold every alphabet, so the dashboard percent-encodes the name.
    if not unquote(x_filename).lower().endswith(".xlsx"):
        raise HTTPException(status_code=415, detail="Upload an .xlsx workbook.")

    try:
        chunks = bytearray()
        async for chunk in request.stream():
            chunks.extend(chunk)
            if len(chunks) > MAX_WORKBOOK_BYTES:
                raise HTTPException(status_code=413, detail="Workbook exceeds the 20 MB upload limit.")
        contents = bytes(chunks)
        return import_portfolio_workbook(contents)
    except WorkbookImportError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
