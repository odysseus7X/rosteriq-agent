import json
import re
from utils.logging import setup_logging

logger = setup_logging("response_parser")


def _wrap_if_bare_answer(parsed: dict, source: str) -> dict:
    """
    If the LLM returned { "answer": "..." } without an "action" key,
    treat it as a final action rather than letting it fall through as
    action=None and wasting loop iterations.
    """
    if "action" not in parsed and "answer" in parsed:
        logger.warning(
            f"[{source}] LLM returned bare 'answer' key with no 'action' — "
            f"wrapping as final to avoid wasted loop iterations."
        )
        return {"action": "final", "input": {"answer": parsed["answer"]}}
    return parsed


def parse_decision(raw: str) -> dict:
    """
    Extract a JSON decision object from the LLM response.

    Handles four cases the model produces in practice:
      1. Pure JSON                     → parse directly
      2. ```json ... ``` fenced block  → strip fences, parse
      3. Text + JSON mixed             → find the first { ... } block and parse that
      4. Bare { "answer": "..." }      → no "action" key, wrap as final
    """
    text = raw.strip()
    
    # At the start of parse_decision, before other checks:
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
            # Model sometimes returns bare {"answer": "..."} without action wrapper
            if "answer" in parsed and "action" not in parsed:
                logger.debug("Bare 'answer' key detected — wrapping as final.")
                return {"action": "final", "input": {"answer": parsed["answer"]}}
            logger.debug(f"Parsed pure JSON: action='{parsed.get('action')}'")
            return parsed
        except json.JSONDecodeError:
            pass

    # Case 1: pure JSON — fastest path
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
            parsed = _wrap_if_bare_answer(parsed, "pure JSON")
            logger.debug(f"Parsed pure JSON: action='{parsed.get('action')}'")
            return parsed
        except json.JSONDecodeError:
            pass  # fall through to extraction

    # Case 2: markdown-fenced block
    if "```" in text:
        fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if fence_match:
            try:
                parsed = json.loads(fence_match.group(1))
                parsed = _wrap_if_bare_answer(parsed, "fenced JSON")
                logger.debug(f"Parsed fenced JSON: action='{parsed.get('action')}'")
                return parsed
            except json.JSONDecodeError:
                pass

    # Case 3: text mixed with JSON — find the last { ... } block
    # (model often puts reasoning first, JSON last)
    json_candidates = re.findall(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)?\}", text, re.DOTALL)
    for candidate in reversed(json_candidates):  # try last match first
        try:
            parsed = json.loads(candidate)
            parsed = _wrap_if_bare_answer(parsed, "mixed JSON")
            if "action" in parsed:  # confirm it's a tool decision
                logger.warning(
                    f"Extracted JSON from mixed response. "
                    f"Model produced non-JSON text before/after — check prompt compliance. "
                    f"action='{parsed.get('action')}'"
                )
                return parsed
        except json.JSONDecodeError:
            continue

    # Nothing parseable found — treat whole response as final answer
    logger.warning(f"No valid JSON found in response — treating as final answer. Raw: {raw[:200]}")
    return {"action": "final", "input": {"answer": raw}}