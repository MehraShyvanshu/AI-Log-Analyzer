"""
token_ledger.py — shared in-memory token usage tracker.
Records every OpenAI API call with prompt/completion tokens, cost, and source.
gpt-4o-mini pricing: $0.150 / 1M input tokens, $0.600 / 1M output tokens
"""
import threading
from datetime import datetime

# gpt-4o-mini pricing (USD per 1M tokens)
PRICE_INPUT_PER_M  = 0.150
PRICE_OUTPUT_PER_M = 0.600

_lock    = threading.Lock()
_records = []   # list of individual call records


def record(source: str, prompt_tokens: int, completion_tokens: int):
    """
    Record a single OpenAI API call.
    source: 'analyze' | 'chat'
    """
    cost = (
        (prompt_tokens     / 1_000_000) * PRICE_INPUT_PER_M +
        (completion_tokens / 1_000_000) * PRICE_OUTPUT_PER_M
    )
    entry = {
        "timestamp":         datetime.utcnow().isoformat(),
        "source":            source,
        "prompt_tokens":     prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens":      prompt_tokens + completion_tokens,
        "cost_usd":          round(cost, 6),
    }
    with _lock:
        _records.append(entry)
    return entry


def get_summary():
    with _lock:
        records = list(_records)

    total_prompt      = sum(r["prompt_tokens"]     for r in records)
    total_completion  = sum(r["completion_tokens"]  for r in records)
    total_tokens      = sum(r["total_tokens"]       for r in records)
    total_cost        = sum(r["cost_usd"]           for r in records)

    by_source = {}
    for r in records:
        s = r["source"]
        if s not in by_source:
            by_source[s] = {"calls": 0, "prompt_tokens": 0,
                            "completion_tokens": 0, "total_tokens": 0, "cost_usd": 0.0}
        by_source[s]["calls"]             += 1
        by_source[s]["prompt_tokens"]     += r["prompt_tokens"]
        by_source[s]["completion_tokens"] += r["completion_tokens"]
        by_source[s]["total_tokens"]      += r["total_tokens"]
        by_source[s]["cost_usd"]          = round(by_source[s]["cost_usd"] + r["cost_usd"], 6)

    return {
        "total_calls":        len(records),
        "total_prompt_tokens":     total_prompt,
        "total_completion_tokens": total_completion,
        "total_tokens":       total_tokens,
        "total_cost_usd":     round(total_cost, 6),
        "by_source":          by_source,
        "recent":             records[-20:],   # last 20 calls
        "model":              "gpt-4o-mini",
        "pricing": {
            "input_per_1m_usd":  PRICE_INPUT_PER_M,
            "output_per_1m_usd": PRICE_OUTPUT_PER_M,
        }
    }


def reset():
    with _lock:
        _records.clear()
