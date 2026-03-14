import json
import re
from utils.logging import setup_logging

logger = setup_logging("response_parser")


def parse_decision(raw: str) -> dict:
    """
    Extract a JSON decision object from the LLM response.

    Handles three cases the model produces in practice:
      1. Pure JSON                     → parse directly
      2. ```json ... ``` fenced block  → strip fences, parse
      3. Text + JSON mixed             → find the first { ... } block and parse that
    """
    text = raw.strip()

    # Case 1: pure JSON — fastest path
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
            logger.debug(f"Parsed pure JSON: action='{parsed.get('action')}'")
            return parsed
        except json.JSONDecodeError:
            pass  # fall through to extraction

    # Case 2: markdown-fenced block
    if "```" in text:
        import re
        fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if fence_match:
            try:
                parsed = json.loads(fence_match.group(1))
                logger.debug(f"Parsed fenced JSON: action='{parsed.get('action')}'")
                return parsed
            except json.JSONDecodeError:
                pass

    # Case 3: text mixed with JSON — find the last { ... } block
    # (model often puts reasoning first, JSON last)
    import re
    json_candidates = re.findall(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)?\}", text, re.DOTALL)
    for candidate in reversed(json_candidates):  # try last match first
        try:
            parsed = json.loads(candidate)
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
