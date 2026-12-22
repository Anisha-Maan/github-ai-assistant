"""Provider-neutral text generation with Gemini and OpenAI adapters."""
import asyncio
import logging
import time
from contextvars import ContextVar

from app.core.config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    INPUT_COST_PER_MILLION,
    LLM_PROVIDER,
    OPENAI_API_KEY,
    OPENAI_MODEL,
    OUTPUT_COST_PER_MILLION,
)

logger = logging.getLogger(__name__)
usage_records: ContextVar[list[dict] | None] = ContextVar("usage_records", default=None)


class LLMConfigurationError(RuntimeError):
    """Non-retryable error for missing keys or invalid provider configuration."""


def log_usage(input_tokens: int | None, output_tokens: int | None, elapsed: float):
    cost = None
    if input_tokens is not None and output_tokens is not None and INPUT_COST_PER_MILLION and OUTPUT_COST_PER_MILLION:
        try:
            cost = (input_tokens * float(INPUT_COST_PER_MILLION) + output_tokens * float(OUTPUT_COST_PER_MILLION)) / 1_000_000
        except ValueError:
            logger.warning("Invalid configured token prices")
    logger.info(
        "llm_usage provider=%s input_tokens=%s output_tokens=%s estimated_cost=%s latency_seconds=%.3f",
        LLM_PROVIDER, input_tokens, output_tokens, cost, elapsed,
    )
    records = usage_records.get()
    if records is not None:
        records.append({
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated_cost": cost,
            "latency_seconds": elapsed,
        })


async def generate_text(prompt: str, *, json_mode: bool = False) -> str:
    if LLM_PROVIDER not in {"gemini", "openai"}:
        raise LLMConfigurationError("LLM_PROVIDER must be gemini or openai")
    if LLM_PROVIDER == "openai" and not OPENAI_API_KEY:
        raise LLMConfigurationError("OPENAI_API_KEY is not configured")
    if LLM_PROVIDER == "gemini" and not GEMINI_API_KEY:
        raise LLMConfigurationError("GEMINI_API_KEY is not configured")

    for attempt in range(2):
        start = time.perf_counter()
        try:
            if LLM_PROVIDER == "openai":
                from openai import OpenAI
                client = OpenAI(api_key=OPENAI_API_KEY, timeout=45, max_retries=0)
                response = await asyncio.to_thread(
                    client.chat.completions.create,
                    model=OPENAI_MODEL,
                    messages=[{"role": "user", "content": prompt}],
                    response_format={"type": "json_object"} if json_mode else None,
                    max_tokens=2048,
                )
                choice = response.choices[0]
                if getattr(choice, "finish_reason", None) == "length":
                    logger.warning("OpenAI response truncated at max_tokens")
                usage = response.usage
                log_usage(
                    usage.prompt_tokens if usage else None,
                    usage.completion_tokens if usage else None,
                    time.perf_counter() - start,
                )
                return choice.message.content or ""

            import google.generativeai as genai
            genai.configure(api_key=GEMINI_API_KEY)
            model = genai.GenerativeModel(GEMINI_MODEL)
            config = {"max_output_tokens": 2048}
            if json_mode:
                config["response_mime_type"] = "application/json"
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    model.generate_content,
                    prompt,
                    generation_config=config,
                    request_options={"timeout": 45},
                ),
                timeout=50,
            )
            usage = getattr(response, "usage_metadata", None)
            log_usage(
                getattr(usage, "prompt_token_count", None),
                getattr(usage, "candidates_token_count", None),
                time.perf_counter() - start,
            )
            try:
                text = response.text or ""
            except ValueError as exc:
                logger.warning("Gemini response had no accessible text: %s", exc)
                return ""
            return text
        except LLMConfigurationError:
            raise
        except Exception:
            logger.exception("LLM request failed (attempt %s)", attempt + 1)
            if attempt:
                raise
            await asyncio.sleep(0.5)
    return ""
