
import json

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAIError

from .ai_client import get_ai_client
from .config import settings
from .prompts import ASK_INSTRUCTIONS, REPORT_INSTRUCTIONS
from .schemas import (
    AIAskRequest,
    AIAskResponse,
    AIReportDraft,
    AIReportRequest,
    AIReportResponse,
    RiskExplanation,
)

app = FastAPI(
    title=settings.APP_NAME,
    description="AI-powered portfolio diagnosis and Q&A",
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
    allow_headers=["Content-Type"],
)


@app.get("/")
def root():
    return {
        "service": "ai-service",
        "message": "Welcome to AI Portfolio Doctor"
    }


@app.get("/health")
def health_check():
    return {
        "service": "ai-service",
        "status": "healthy",
        "provider": settings.AI_PROVIDER,
        "model": settings.OPENAI_MODEL,
        "api_key_configured": bool(settings.OPENAI_API_KEY)
    }


def _parsed_output(response):
    for output in response.output:
        if output.type != "message":
            continue
        for item in output.content:
            if item.type == "output_text" and item.parsed is not None:
                return item.parsed
    raise HTTPException(
        status_code=502,
        detail="The AI service did not return a usable response. Please try again.",
    )


def _require_api_key() -> None:
    if settings.AI_PROVIDER != "openai":
        raise HTTPException(status_code=503, detail="Configured AI provider is not supported.")
    if not settings.OPENAI_API_KEY:
        raise HTTPException(status_code=503, detail="AI reporting is unavailable because no API key is configured.")


def _provider_failure(error: OpenAIError, operation: str) -> HTTPException:
    status = getattr(error, "status_code", None)
    code = getattr(error, "code", None)
    if status == 429 and code in {"credit_balance_exhausted", "insufficient_quota"}:
        return HTTPException(
            status_code=503,
            detail="The AI provider account has no credits remaining. Add provider credits or configure another API key.",
        )
    if status == 429:
        return HTTPException(
            status_code=503,
            detail="The AI provider is temporarily rate limiting requests. Please try again shortly.",
        )
    if status == 401:
        return HTTPException(
            status_code=503,
            detail="The AI provider rejected the configured API key. Check the AI service settings.",
        )
    if status is None:
        return HTTPException(
            status_code=502,
            detail="Could not reach the AI provider. Check the AI service network connection and try again.",
        )
    return HTTPException(
        status_code=502,
        detail=f"The AI provider could not complete the {operation}. Please try again.",
    )


@app.post("/api/ai/report", response_model=AIReportResponse)
async def create_ai_report(request: AIReportRequest) -> AIReportResponse:
    _require_api_key()
    context = request.context
    payload = context.model_dump(mode="json")
    try:
        async with get_ai_client() as client:
            response = await client.responses.parse(
                model=settings.OPENAI_MODEL,
                instructions=REPORT_INSTRUCTIONS,
                input=json.dumps(payload, ensure_ascii=False),
                text_format=AIReportDraft,
                max_output_tokens=3000,
                store=False,
            )
        draft = _parsed_output(response)
    except OpenAIError as error:
        raise _provider_failure(error, "report") from error

    expected_indices = set(range(len(context.findings)))
    received_indices = [item.finding_index for item in draft.risk_explanations]
    if len(received_indices) != len(expected_indices) or set(received_indices) != expected_indices:
        raise HTTPException(status_code=502, detail="The AI response did not explain every portfolio finding.")

    explanations = {
        item.finding_index: item.explanation.strip()
        for item in draft.risk_explanations
    }
    return AIReportResponse(
        summary=draft.summary.strip(),
        risk_explanations=[
            RiskExplanation(
                title=finding.title,
                severity=finding.severity,
                explanation=explanations[index],
            )
            for index, finding in enumerate(context.findings)
        ],
        recommendations=[item.strip() for item in draft.recommendations if item.strip()][:4],
    )


@app.post("/api/ai/ask", response_model=AIAskResponse)
async def answer_portfolio_question(request: AIAskRequest) -> AIAskResponse:
    _require_api_key()
    payload = {
        "portfolio_context": request.context.model_dump(mode="json"),
        "question": request.question,
    }
    try:
        async with get_ai_client() as client:
            response = await client.responses.parse(
                model=settings.OPENAI_MODEL,
                instructions=ASK_INSTRUCTIONS,
                input=json.dumps(payload, ensure_ascii=False),
                text_format=AIAskResponse,
                max_output_tokens=500,
                store=False,
            )
        parsed = _parsed_output(response)
    except OpenAIError as error:
        raise _provider_failure(error, "answer") from error
    return AIAskResponse(answer=parsed.answer.strip())
