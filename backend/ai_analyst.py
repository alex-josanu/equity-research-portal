from __future__ import annotations

import json
import os
import queue
import threading
from typing import Any, Dict

from google import genai
from google.genai import types
from pydantic import ValidationError

from schemas import AICommentarySchema, FinancialDataPayload

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_TIMEOUT_MS = 12_000
GEMINI_HARD_TIMEOUT_SECONDS = 13.5


def get_gemini_model() -> str:
    return (os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()

SYSTEM_INSTRUCTION = (
    "You are a senior institutional equity research analyst writing a concise Wall Street "
    "Tear Sheet commentary. You are given pre-calculated financial metrics in JSON. "
    "Never recalculate ratios, growth rates, margins, or upside percentages, and never invent "
    "figures that are not present in the input JSON. Produce strictly qualitative synthesis "
    "adhering to the required JSON schema and length limits."
)


class AIAnalystError(RuntimeError):
    """Raised when Gemini commentary generation fails."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def build_compact_prompt_payload(financial_data: FinancialDataPayload) -> str:
    """Serialize a minimal, pre-calculated summary JSON payload to conserve LLM tokens."""
    compact: Dict[str, Any] = {
        "ticker": financial_data.ticker,
        "name": financial_data.company_name,
        "sector": financial_data.sector,
        "industry": financial_data.industry,
        "currency": financial_data.metrics.currency,
        "price": financial_data.metrics.current_price,
        "target": financial_data.valuation.target_price,
        "upside_pct": financial_data.valuation.implied_upside_pct,
        "pe": financial_data.metrics.trailing_pe,
        "fwd_pe": financial_data.metrics.forward_pe,
        "ev_ebitda": financial_data.metrics.ev_to_ebitda,
        "rev_3y": [
            {"y": row.year, "rev": row.revenue, "g_pct": row.yoy_revenue_growth_pct}
            for row in financial_data.annual_financials
        ],
        "fcf_3y": [
            {"y": row.year, "fcf": row.free_cash_flow, "m_pct": row.fcf_margin_pct}
            for row in financial_data.annual_financials
        ],
        "op_margin_3y": [
            {"y": row.year, "m_pct": row.operating_margin_pct}
            for row in financial_data.annual_financials
        ],
        "summary": financial_data.business_summary,
    }
    return json.dumps(compact, separators=(",", ":"), ensure_ascii=True)


def generate_ai_commentary(financial_data: FinancialDataPayload) -> AICommentarySchema:
    """Call Gemini 2.5 Flash with strict JSON schema output and tight token caps."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise AIAnalystError(
            "GEMINI_API_KEY is not configured on the server.",
            status_code=503,
        )

    compact_json = build_compact_prompt_payload(financial_data)
    prompt = (
        "Analyze the following pre-calculated equity snapshot and return an institutional "
        "qualitative tear sheet assessment matching the JSON schema.\n"
        "Constraints:\n"
        "- executive_summary: exactly 2 concise institutional sentences.\n"
        "- investment_thesis: exactly 3 concise bullets (max 30 words each).\n"
        "- economic_moat: 1 concise paragraph (max 70 words).\n"
        "- key_catalysts: 3 concise catalysts.\n"
        "- risks_and_mitigants: 2 to 3 concise risk/mitigant pairs.\n"
        f"Data:{compact_json}"
    )

    def _call_gemini():
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS),
        )
        return client.models.generate_content(
            model=get_gemini_model(),
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=AICommentarySchema,
                max_output_tokens=700,
                temperature=0.2,
            ),
        )

    result_queue: queue.Queue[tuple[bool, Any]] = queue.Queue(maxsize=1)

    def _worker() -> None:
        try:
            result_queue.put((True, _call_gemini()))
        except BaseException as exc:  # noqa: BLE001
            result_queue.put((False, exc))

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    try:
        ok, result = result_queue.get(timeout=GEMINI_HARD_TIMEOUT_SECONDS)
    except queue.Empty as exc:
        raise AIAnalystError(
            f"Gemini API request timed out after {GEMINI_HARD_TIMEOUT_SECONDS:.1f}s.",
            status_code=504,
        ) from exc

    if not ok:
        raise AIAnalystError(
            f"Gemini API request failed: {result}",
            status_code=502,
        ) from result

    response = result

    raw_text = (getattr(response, "text", None) or "").strip()
    if not raw_text:
        raise AIAnalystError(
            "Gemini API returned an empty response.",
            status_code=502,
        )

    try:
        return AICommentarySchema.model_validate_json(raw_text)
    except ValidationError as exc:
        raise AIAnalystError(
            f"Gemini response failed schema validation: {exc.errors()}",
            status_code=502,
        ) from exc
