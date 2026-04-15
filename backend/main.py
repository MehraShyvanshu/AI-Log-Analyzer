from fastapi import FastAPI, WebSocket, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

import asyncio
import json
import os
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root BEFORE any module that reads env vars (like grafana_loki)
_project_root = Path(__file__).resolve().parent.parent
load_dotenv(_project_root / ".env")

from backend.logger import logs, logger, load_old_logs
from backend.tracing import generate_trace_id, set_trace_id
from backend.sample_app import run_continuous_operations, init_app
from backend.agent import analyze_log
from backend import token_ledger

app = FastAPI(title="AI Log Analyzer")

# =========================
# CORS
# =========================
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================
# Serve frontend
# =========================
app.mount("/static", StaticFiles(directory="frontend"), name="static")


@app.get("/")
def serve_ui():
    response = FileResponse("frontend/index.html")
    response.headers["Cache-Control"] = "no-store"
    return response


# =========================
# INIT
# =========================
load_old_logs()

simulation_active = False
simulation_task = None


# =========================
# TRACE MIDDLEWARE
# =========================
@app.middleware("http")
async def trace_middleware(request: Request, call_next):
    trace_id = generate_trace_id()
    set_trace_id(trace_id)
    response = await call_next(request)
    response.headers["X-Trace-ID"] = trace_id
    if request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-store"
    return response


# =========================
# STARTUP
# =========================
@app.on_event("startup")
async def startup_event():
    init_app()
    logger.info("Server started")


# =========================
# API ENDPOINTS
# =========================

@app.post("/api/start-logs")
async def start_logs():
    global simulation_active, simulation_task

    if simulation_active:
        return {"status": "already_running"}

    simulation_active = True
    simulation_task = asyncio.create_task(run_continuous_operations())

    logger.info("Started continuous logs")

    return {"status": "started"}


@app.post("/api/stop-logs")
async def stop_logs():
    global simulation_active, simulation_task

    simulation_active = False

    if simulation_task:
        simulation_task.cancel()

    logger.info("Stopped logs")

    return {"status": "stopped"}


@app.get("/api/logs")
def get_logs():
    parsed = []

    for log in logs:
        try:
            parsed.append(json.loads(log))
        except Exception:
            parsed.append({"raw": log})

    return {
        "total": len(parsed),
        "logs": parsed
    }


@app.delete("/api/logs")
def clear_logs():
    count = len(logs)
    logs.clear()

    logger.info(f"Cleared {count} logs")

    return {"cleared": count}


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "logs": len(logs),
        "simulation_running": simulation_active,
        "time": datetime.utcnow().isoformat()
    }


@app.get("/api/token-usage")
def get_token_usage():
    return token_ledger.get_summary()


@app.delete("/api/token-usage")
def reset_token_usage():
    token_ledger.reset()
    return {"status": "reset"}


from starlette.concurrency import run_in_threadpool
from typing import List

# =========================
# 🔥 FIXED AI ANALYSIS API
# =========================
@app.post("/api/analyze")
async def analyze(request: Request):
    try:
        data = await request.json()

        log_message = data.get("log_message", "")
        log_level = data.get("log_level", "ERROR")
        file_info = data.get("file_info", {})
        
        # Ensure file_info has all necessary fields
        if "file_path" not in file_info and "file" in file_info:
            # Try to resolve full path if only filename is provided
            file_info["file_path"] = file_info.get("file", "")

        # Run synchronous analyze_log in a background thread to prevent blocking event loop
        result = await run_in_threadpool(
            analyze_log,
            log_message=log_message,
            log_level=log_level,
            file_info=file_info
        )

        return result

    except Exception as e:
        logger.error(f"Analyze API failed: {str(e)}")
        return {
            "status": "error",
            "analysis": f"Analysis failed: {str(e)}"
        }
    
@app.get("/api/analytics")
def get_analytics():
    parsed = []
    for log in logs:
        try:
            parsed.append(json.loads(log))
        except Exception:
            pass

    # Bucket logs by minute
    buckets = {}
    for log in parsed:
        try:
            ts = datetime.fromisoformat(log["timestamp"].replace("Z", "+00:00"))
            key = ts.strftime("%H:%M")
        except Exception:
            key = "unknown"
        if key not in buckets:
            buckets[key] = {"total": 0, "error": 0, "warning": 0, "info": 0}
        buckets[key]["total"] += 1
        level = log.get("level", "INFO").upper()
        if level == "ERROR":
            buckets[key]["error"] += 1
        elif level == "WARNING":
            buckets[key]["warning"] += 1
        else:
            buckets[key]["info"] += 1

    labels = sorted(buckets.keys())
    total_series   = [buckets[l]["total"]   for l in labels]
    error_series   = [buckets[l]["error"]   for l in labels]
    warning_series = [buckets[l]["warning"] for l in labels]
    info_series    = [buckets[l]["info"]    for l in labels]

    error_pct = [
        round(error_series[i] / total_series[i] * 100, 1) if total_series[i] else 0
        for i in range(len(labels))
    ]

    # Throughput = logs per minute
    throughput = total_series

    # Top error messages
    from collections import Counter
    error_msgs = [log["message"] for log in parsed if log.get("level", "").upper() == "ERROR"]
    top_errors = Counter(error_msgs).most_common(5)

    # Level distribution
    total = len(parsed)
    level_dist = {
        "INFO":    sum(1 for l in parsed if l.get("level", "").upper() == "INFO"),
        "WARNING": sum(1 for l in parsed if l.get("level", "").upper() == "WARNING"),
        "ERROR":   sum(1 for l in parsed if l.get("level", "").upper() == "ERROR"),
    }

    return {
        "labels": labels,
        "error_pct": error_pct,
        "throughput": throughput,
        "log_count": total_series,
        "error_count": error_series,
        "warning_count": warning_series,
        "info_count": info_series,
        "level_distribution": level_dist,
        "top_errors": [{"message": m, "count": c} for m, c in top_errors],
        "total_logs": total,
    }


# =========================
# 🤖 CHAT API — Tool-calling agent
# =========================

def _parse_relative_time(expr: str) -> datetime | None:
    """Convert expressions like '30m', '2h', '1d', '7d' to a UTC datetime cutoff."""
    if not expr:
        return None
    expr = expr.strip().lower()
    import re
    m = re.match(r"(\d+)\s*(m|min|mins|minutes?|h|hr|hrs|hours?|d|day|days?)", expr)
    if not m:
        return None
    val, unit = int(m.group(1)), m.group(2)[0]
    seconds = val * {"m": 60, "h": 3600, "d": 86400}[unit]
    return datetime.utcnow() - __import__("datetime").timedelta(seconds=seconds)


def _all_parsed_logs() -> list:
    """Return all in-memory logs parsed as dicts."""
    result = []
    for raw in logs:
        try:
            result.append(json.loads(raw))
        except Exception:
            pass
    return result


def _tool_query_logs(level: str = None, start_time: str = None,
                     end_time: str = None, search_text: str = None,
                     limit: int = 100) -> dict:
    """
    Fetch logs with flexible filters.
    start_time / end_time: relative like '30m','2h','1d' OR ISO timestamp string.
    level: INFO | WARNING | ERROR (optional)
    search_text: substring match on message (optional)
    limit: max logs to return (default 100, max 2000)
    """
    all_logs = _all_parsed_logs()
    limit = min(int(limit or 100), 2000)

    def parse_cutoff(expr):
        if not expr:
            return None
        # Try relative first
        dt = _parse_relative_time(expr)
        if dt:
            return dt
        # Try ISO
        try:
            return datetime.fromisoformat(expr.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return None

    start_dt = parse_cutoff(start_time)
    end_dt   = parse_cutoff(end_time)

    filtered = []
    for l in all_logs:
        if level and l.get("level", "").upper() != level.upper():
            continue
        if search_text and search_text.lower() not in l.get("message", "").lower():
            continue
        if start_dt or end_dt:
            try:
                ts = datetime.fromisoformat(l["timestamp"].replace("Z", "+00:00")).replace(tzinfo=None)
                if start_dt and ts < start_dt:
                    continue
                if end_dt and ts > end_dt:
                    continue
            except Exception:
                pass
        filtered.append(l)

    # Return most recent first, capped at limit
    result = filtered[-limit:]
    return {
        "total_matched": len(filtered),
        "returned": len(result),
        "logs": [
            {
                "timestamp": l.get("timestamp"),
                "level":     l.get("level"),
                "message":   l.get("message"),
                "file":      l.get("file"),
                "line":      l.get("line"),
                "code_snippet": l.get("code_snippet"),
            }
            for l in result
        ]
    }


def _tool_get_log_stats(start_time: str = None, end_time: str = None) -> dict:
    """Return counts by level and top errors for a given time window."""
    raw = _tool_query_logs(start_time=start_time, end_time=end_time, limit=2000)
    all_l = raw["logs"]
    from collections import Counter
    errors  = [l for l in all_l if l.get("level", "").upper() == "ERROR"]
    warns   = [l for l in all_l if l.get("level", "").upper() == "WARNING"]
    infos   = [l for l in all_l if l.get("level", "").upper() == "INFO"]
    top_err = Counter(l["message"] for l in errors).most_common(5)
    return {
        "total": len(all_l),
        "info":  len(infos),
        "warning": len(warns),
        "error": len(errors),
        "error_pct": round(len(errors) / len(all_l) * 100, 1) if all_l else 0,
        "top_errors": [{"message": m, "count": c} for m, c in top_err],
        "time_window": {"start": start_time, "end": end_time}
    }


def _tool_get_top_errors(start_time: str = None, end_time: str = None, limit: int = 10) -> dict:
    """Return top N most frequent error messages in a time window."""
    raw = _tool_query_logs(level="ERROR", start_time=start_time, end_time=end_time, limit=2000)
    from collections import Counter
    counts = Counter(l["message"] for l in raw["logs"]).most_common(int(limit))
    return {
        "top_errors": [
            {"message": m, "count": c, "sample": next(
                (l for l in raw["logs"] if l["message"] == m), {}
            )}
            for m, c in counts
        ],
        "time_window": {"start": start_time, "end": end_time}
    }


def _tool_search_codebase(query: str) -> dict:
    """Search the indexed project codebase for relevant code context."""
    from backend.rag import search_codebase
    results = search_codebase(query, results_count=4)
    if results.get("status") != "success":
        return {"results": []}
    return {
        "results": [
            {"file": r.get("file_path"), "preview": r.get("preview")}
            for r in results.get("results", [])
        ]
    }


def _tool_get_logs_by_trace(trace_id: str) -> dict:
    """
    Fetch all logs belonging to a specific trace_id.
    Returns them in chronological order with a debug summary.
    """
    all_logs = _all_parsed_logs()
    matched = [
        l for l in all_logs
        if l.get("trace_id", "").strip() == trace_id.strip()
    ]
    matched.sort(key=lambda l: l.get("timestamp", ""))

    levels = [l.get("level", "INFO").upper() for l in matched]
    from collections import Counter
    level_counts = dict(Counter(levels))
    errors   = [l for l in matched if l.get("level", "").upper() == "ERROR"]
    warnings = [l for l in matched if l.get("level", "").upper() == "WARNING"]

    return {
        "trace_id": trace_id,
        "total_logs": len(matched),
        "level_counts": level_counts,
        "has_errors": len(errors) > 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "timeline": [
            {
                "timestamp":    l.get("timestamp"),
                "level":        l.get("level"),
                "message":      l.get("message"),
                "file":         l.get("file"),
                "line":         l.get("line"),
                "function":     l.get("function"),
                "code_snippet": l.get("code_snippet"),
            }
            for l in matched
        ]
    }


def _tool_search_logs_by_field(field: str, value: str,
                               start_time: str = None, end_time: str = None,
                               limit: int = 100) -> dict:
    """
    Search logs where a specific field contains a value.
    Works for any field: user/email/userId in message, file, function,
    transaction_id, server, product — anything embedded in log messages or metadata.
    Does a case-insensitive substring match on the field value.
    If field is 'message' or 'any', searches across all string fields.
    """
    all_logs = _all_parsed_logs()
    limit = min(int(limit or 100), 2000)
    value_lower = value.lower()

    def parse_cutoff(expr):
        if not expr:
            return None
        dt = _parse_relative_time(expr)
        if dt:
            return dt
        try:
            return datetime.fromisoformat(expr.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return None

    start_dt = parse_cutoff(start_time)
    end_dt   = parse_cutoff(end_time)

    matched = []
    for l in all_logs:
        # Time filter
        if start_dt or end_dt:
            try:
                ts = datetime.fromisoformat(l["timestamp"].replace("Z", "+00:00")).replace(tzinfo=None)
                if start_dt and ts < start_dt:
                    continue
                if end_dt and ts > end_dt:
                    continue
            except Exception:
                pass

        # Field match
        if field.lower() in ("any", "message", "all"):
            # Search across all string fields
            haystack = " ".join(str(v) for v in l.values() if v).lower()
            if value_lower not in haystack:
                continue
        else:
            field_val = str(l.get(field, "")).lower()
            # Also check message body for embedded values (e.g. email in message)
            msg_val   = str(l.get("message", "")).lower()
            if value_lower not in field_val and value_lower not in msg_val:
                continue

        matched.append(l)

    result = matched[-limit:]
    from collections import Counter
    level_counts = dict(Counter(l.get("level", "INFO").upper() for l in matched))

    return {
        "field": field,
        "value": value,
        "total_matched": len(matched),
        "returned": len(result),
        "level_counts": level_counts,
        "logs": [
            {
                "timestamp":    l.get("timestamp"),
                "level":        l.get("level"),
                "message":      l.get("message"),
                "file":         l.get("file"),
                "line":         l.get("line"),
                "function":     l.get("function"),
                "trace_id":     l.get("trace_id"),
                "code_snippet": l.get("code_snippet"),
            }
            for l in result
        ]
    }


def _tool_search_logs_by_pattern(pattern: str, start_time: str = None,
                                  end_time: str = None, limit: int = 100) -> dict:
    """
    Search log messages using a regex pattern.
    Useful for finding logs matching dynamic patterns like error codes,
    HTTP status codes, specific exception types, etc.
    """
    import re
    all_logs = _all_parsed_logs()
    limit = min(int(limit or 100), 2000)

    def parse_cutoff(expr):
        if not expr:
            return None
        dt = _parse_relative_time(expr)
        if dt:
            return dt
        try:
            return datetime.fromisoformat(expr.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return None

    start_dt = parse_cutoff(start_time)
    end_dt   = parse_cutoff(end_time)

    try:
        compiled = re.compile(pattern, re.IGNORECASE)
    except re.error as e:
        return {"error": f"Invalid regex pattern: {e}"}

    matched = []
    for l in all_logs:
        if start_dt or end_dt:
            try:
                ts = datetime.fromisoformat(l["timestamp"].replace("Z", "+00:00")).replace(tzinfo=None)
                if start_dt and ts < start_dt:
                    continue
                if end_dt and ts > end_dt:
                    continue
            except Exception:
                pass
        if compiled.search(l.get("message", "")):
            matched.append(l)

    result = matched[-limit:]
    return {
        "pattern": pattern,
        "total_matched": len(matched),
        "returned": len(result),
        "logs": [
            {
                "timestamp": l.get("timestamp"),
                "level":     l.get("level"),
                "message":   l.get("message"),
                "file":      l.get("file"),
                "line":      l.get("line"),
                "trace_id":  l.get("trace_id"),
                "code_snippet": l.get("code_snippet"),
            }
            for l in result
        ]
    }


def _tool_get_unique_values(field: str, start_time: str = None,
                             end_time: str = None) -> dict:
    """
    Get all unique values for a metadata field (trace_id, file, function, level).
    Useful when user asks 'list all trace IDs' or 'which files have errors'.
    """
    all_logs = _all_parsed_logs()

    def parse_cutoff(expr):
        if not expr:
            return None
        dt = _parse_relative_time(expr)
        if dt:
            return dt
        try:
            return datetime.fromisoformat(expr.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return None

    start_dt = parse_cutoff(start_time)
    end_dt   = parse_cutoff(end_time)

    from collections import Counter
    counts = Counter()
    for l in all_logs:
        if start_dt or end_dt:
            try:
                ts = datetime.fromisoformat(l["timestamp"].replace("Z", "+00:00")).replace(tzinfo=None)
                if start_dt and ts < start_dt:
                    continue
                if end_dt and ts > end_dt:
                    continue
            except Exception:
                pass
        val = l.get(field)
        if val:
            counts[str(val)] += 1

    return {
        "field": field,
        "unique_count": len(counts),
        "values": [
            {"value": v, "log_count": c}
            for v, c in counts.most_common(50)
        ]
    }


def _tool_analyze_and_fix(log_message: str, log_level: str = "ERROR",
                           file: str = "", file_path: str = "",
                           line: int = None, code_snippet: str = "") -> dict:
    """
    Run the full AI analysis + fix pipeline on a specific log entry.
    Returns root_cause, fix steps, exact line number, buggy code, fixed code,
    and changes[] ready for apply-fix.
    Use this when user asks to analyze/fix/explain a specific error.
    """
    # Skip internal infrastructure files — they are not user-fixable app bugs
    skip_files = {"agent.py", "logger.py", "main.py", "rag.py", "tracing.py",
                  "grafana_loki.py", "websocket_manager.py"}
    if os.path.basename(file or "") in skip_files:
        return {
            "status": "skipped",
            "message": f"{file} is an internal infrastructure file — not analyzed for fixes."
        }

    file_info = {
        "file":         file,
        "file_path":    file_path,
        "line":         line,
        "code_snippet": code_snippet,
    }
    result = analyze_log(
        log_message=log_message,
        log_level=log_level,
        file_info=file_info
    )
    if result.get("status") == "success":
        try:
            parsed = json.loads(result["analysis"])
            # Don't return fallback responses as fix data
            if parsed.get("status") == "fallback":
                return {"status": "error", "message": parsed.get("root_cause", "Analysis failed")}
            return {"status": "success", "analysis": parsed}
        except Exception:
            pass
    return {"status": "error", "message": "Analysis failed"}


# OpenAI tool schemas
CHAT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "query_logs",
            "description": "Fetch logs with flexible filters by level, time range, and message text. Use for general log queries.",
            "parameters": {
                "type": "object",
                "properties": {
                    "level":       {"type": "string", "enum": ["INFO", "WARNING", "ERROR"]},
                    "start_time":  {"type": "string", "description": "Relative: '30m','2h','1d' or ISO timestamp"},
                    "end_time":    {"type": "string", "description": "End of window, omit for now"},
                    "search_text": {"type": "string", "description": "Substring to match in message"},
                    "limit":       {"type": "integer", "description": "Max logs (default 100, max 2000)"}
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_log_stats",
            "description": "Get counts by level, error %, and top errors for any time window. Use for summary/overview questions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_time": {"type": "string", "description": "e.g. '12h', '1d', '30m'"},
                    "end_time":   {"type": "string"}
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_top_errors",
            "description": "Get most frequent error messages ranked by count in a time window.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_time": {"type": "string"},
                    "end_time":   {"type": "string"},
                    "limit":      {"type": "integer", "description": "Top N errors (default 10)"}
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_logs_by_trace",
            "description": "Fetch ALL logs for a specific trace_id in chronological order with a debug summary. Use when user provides a trace ID or asks to trace a request.",
            "parameters": {
                "type": "object",
                "properties": {
                    "trace_id": {"type": "string", "description": "The exact trace ID string"}
                },
                "required": ["trace_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_logs_by_field",
            "description": "Search logs by any field or value — user email, userId, transaction ID, server name, file, function, or any keyword embedded in log messages. Use when user asks about a specific user, entity, or identifier.",
            "parameters": {
                "type": "object",
                "properties": {
                    "field": {
                        "type": "string",
                        "description": "Field to search: 'message', 'file', 'function', 'trace_id', or 'any' to search all fields"
                    },
                    "value":      {"type": "string", "description": "Value to search for (case-insensitive substring match)"},
                    "start_time": {"type": "string"},
                    "end_time":   {"type": "string"},
                    "limit":      {"type": "integer"}
                },
                "required": ["field", "value"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_logs_by_pattern",
            "description": "Search log messages using a regex pattern. Use for finding HTTP status codes, exception types, error codes, or any pattern-based search.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern":    {"type": "string", "description": "Regex pattern to match against log messages"},
                    "start_time": {"type": "string"},
                    "end_time":   {"type": "string"},
                    "limit":      {"type": "integer"}
                },
                "required": ["pattern"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_unique_values",
            "description": "List all unique values for a log field with counts. Use when user asks 'list all trace IDs', 'which files have errors', 'which functions are failing', 'list all users'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "field":      {"type": "string", "description": "Field name: 'trace_id', 'file', 'function', 'level'"},
                    "start_time": {"type": "string"},
                    "end_time":   {"type": "string"}
                },
                "required": ["field"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_and_fix",
            "description": "Run deep AI analysis on a specific error log: finds the exact buggy line, root cause, and generates a code fix with changes[] ready to apply. Use when user asks to analyze, fix, explain root cause of a specific error, or says 'fix this error'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "log_message":   {"type": "string", "description": "The full log message of the error"},
                    "log_level":     {"type": "string", "description": "ERROR, WARNING, INFO"},
                    "file":          {"type": "string", "description": "Filename from the log (e.g. sample_app.py)"},
                    "file_path":     {"type": "string", "description": "Full file path from the log"},
                    "line":          {"type": "integer", "description": "Line number from the log"},
                    "code_snippet":  {"type": "string", "description": "Code snippet at the error line from the log"}
                },
                "required": ["log_message"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_codebase",
            "description": "Search the indexed project source code. Use when asked about root causes, how something is implemented, or to explain code behaviour behind an error.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"}
                },
                "required": ["query"]
            }
        }
    }
]

TOOL_DISPATCH = {
    "query_logs":             lambda args: _tool_query_logs(**args),
    "get_log_stats":          lambda args: _tool_get_log_stats(**args),
    "get_top_errors":         lambda args: _tool_get_top_errors(**args),
    "get_logs_by_trace":      lambda args: _tool_get_logs_by_trace(**args),
    "search_logs_by_field":   lambda args: _tool_search_logs_by_field(**args),
    "search_logs_by_pattern": lambda args: _tool_search_logs_by_pattern(**args),
    "get_unique_values":      lambda args: _tool_get_unique_values(**args),
    "analyze_and_fix":        lambda args: _tool_analyze_and_fix(**args),
    "search_codebase":        lambda args: _tool_search_codebase(**args),
}

SYSTEM_PROMPT = """You are Log Assistant, an expert AI embedded in an AI-powered log analyzer.
You have tools to query live application logs and search the project codebase.

Rules:
- ALWAYS use tools to fetch data before answering questions about logs or code.
- For time-range questions, pass the user's exact phrasing as start_time (e.g. '12h', '30m', '1d').
- For trace ID questions: use get_logs_by_trace with the exact trace ID.
- For user/email/entity questions: use search_logs_by_field with field='any' and the identifier as value.
- For error code or pattern questions: use search_logs_by_pattern with a regex.
- For 'list all X' questions: use get_unique_values with the relevant field.
- When user asks to analyze, fix, or explain errors: FIRST use query_logs or get_top_errors to find the relevant log entries. For EACH fixable error, call analyze_and_fix with the file, file_path, line, and code_snippet from the log.
- SKIP calling analyze_and_fix for logs from internal files: agent.py, logger.py, main.py, rag.py, tracing.py. These are infrastructure files, not user app bugs.
- Only call analyze_and_fix for errors from application files like sample_app.py.
- When analyze_and_fix returns, present each result clearly: file, line number, buggy code, root cause, fix.
- You may call multiple tools in sequence.
- Use code blocks for code. Use bullet points for lists. Be concise but thorough.
- For general questions not related to logs, answer directly without tools.
- Current UTC time: {utc_now}"""


@app.post("/api/chat")
async def chat(request: Request):
    try:
        data = await request.json()
        user_message: str = data.get("message", "").strip()
        history: List[dict] = data.get("history", [])

        if not user_message:
            return {"reply": "Please ask me something about your logs or codebase."}

        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            return {"reply": "⚠️ No OPENAI_API_KEY configured."}

        import requests as req

        def call_openai(messages, tools=None, tool_choice="auto"):
            payload = {
                "model": "gpt-4o-mini",
                "messages": messages,
                "max_tokens": 1500,
                "temperature": 0.3,
            }
            if tools:
                payload["tools"] = tools
                payload["tool_choice"] = tool_choice
            return req.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=payload,
                timeout=40
            )

        # Build message list
        system = SYSTEM_PROMPT.format(utc_now=datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"))
        messages = [{"role": "system", "content": system}]
        for turn in history[-12:]:
            if turn.get("role") in ("user", "assistant") and turn.get("content"):
                messages.append({"role": turn["role"], "content": turn["content"]})
        messages.append({"role": "user", "content": user_message})

        # Agentic loop — allow up to 5 tool call rounds
        fix_data_list  = []  # collect ALL analyze_and_fix results
        chat_tokens    = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "cost_usd": 0.0}
        for _ in range(5):
            resp = await run_in_threadpool(lambda m=messages: call_openai(m, CHAT_TOOLS))
            if resp.status_code != 200:
                return {"reply": f"⚠️ AI error {resp.status_code}: {resp.text}"}

            # Record token usage for this round
            resp_json = resp.json()
            usage     = resp_json.get("usage", {})
            turn_rec  = token_ledger.record(
                source="chat",
                prompt_tokens=usage.get("prompt_tokens", 0),
                completion_tokens=usage.get("completion_tokens", 0)
            )
            chat_tokens["prompt_tokens"]     += turn_rec["prompt_tokens"]
            chat_tokens["completion_tokens"] += turn_rec["completion_tokens"]
            chat_tokens["total_tokens"]      += turn_rec["total_tokens"]
            chat_tokens["cost_usd"]           = round(chat_tokens["cost_usd"] + turn_rec["cost_usd"], 6)

            choice    = resp_json["choices"][0]
            msg       = choice["message"]
            messages.append(msg)

            if choice["finish_reason"] != "tool_calls" or not msg.get("tool_calls"):
                return {
                    "reply":         msg.get("content", "No response generated."),
                    "fix_data_list": fix_data_list,
                    "token_usage":   chat_tokens
                }

            for tc in msg["tool_calls"]:
                fn_name = tc["function"]["name"]
                fn_args = json.loads(tc["function"]["arguments"] or "{}")
                tool_fn = TOOL_DISPATCH.get(fn_name)
                if tool_fn:
                    try:
                        tool_result = await run_in_threadpool(lambda f=tool_fn, a=fn_args: f(a))
                    except Exception as e:
                        tool_result = {"error": str(e)}
                else:
                    tool_result = {"error": f"Unknown tool: {fn_name}"}

                # Collect every successful analyze_and_fix result
                if fn_name == "analyze_and_fix" and tool_result.get("status") == "success":
                    analysis = tool_result.get("analysis", {})
                    # Only add if it has real fix data (not a fallback)
                    if analysis.get("changes") or analysis.get("root_cause") not in (None, "Not provided", ""):
                        fix_data_list.append(analysis)

                messages.append({
                    "role":         "tool",
                    "tool_call_id": tc["id"],
                    "content":      json.dumps(tool_result)
                })

        return {"reply": "I reached the maximum reasoning steps. Please try rephrasing your question.", "fix_data_list": []}

    except Exception as e:
        logger.error(f"Chat API failed: {str(e)}")
        return {"reply": f"⚠️ Something went wrong: {str(e)}"}


@app.post("/api/apply-fix")
async def apply_fix(request: Request):
    data = await request.json()

    file_path   = data.get("file_path") or data.get("file", "")
    changes     = data.get("changes", [])  # [{original, fixed}, ...]
    line_number = data.get("line")

    # Resolve path robustly
    from backend.agent import _resolve_file_path
    if not file_path or not os.path.exists(file_path):
        file_path = _resolve_file_path(file_path, os.path.basename(file_path or ""))

    if not file_path or not os.path.exists(file_path):
        return {"status": "error", "message": f"File not found: {data.get('file_path')}"}

    if not changes:
        return {"status": "error", "message": "No changes provided"}

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        content_str = "".join(lines)
        applied = 0

        for change in changes:
            original = change.get("original", "")
            fixed    = change.get("fixed", "")

            if not original:
                continue

            # Detect indentation from the original line in the file
            # Search for the line preserving its actual indentation
            found = False
            for i, file_line in enumerate(lines):
                if file_line.strip() == original.strip():
                    # Preserve original indentation
                    indent = len(file_line) - len(file_line.lstrip())
                    indent_str = file_line[:indent]

                    if fixed == "":  # deletion
                        lines[i] = ""
                    else:
                        # Re-indent each line of the fix
                        fixed_lines = fixed.splitlines()
                        indented = "\n".join(
                            indent_str + fl.lstrip() if fl.strip() else fl
                            for fl in fixed_lines
                        ) + "\n"
                        lines[i] = indented

                    applied += 1
                    found = True
                    break

            # Fallback: exact substring replace in full content
            if not found and original in content_str:
                content_str = content_str.replace(original, fixed, 1)
                applied += 1
                found = True

        # If nothing matched by content, fall back to line number for first change
        if applied == 0 and line_number and str(line_number) not in ("Unknown", "None", ""):
            try:
                idx   = int(line_number) - 1
                fixed = changes[0].get("fixed", "").strip()
                if 0 <= idx < len(lines):
                    indent     = len(lines[idx]) - len(lines[idx].lstrip())
                    indent_str = lines[idx][:indent]
                    lines[idx] = indent_str + fixed + "\n"
                    applied += 1
            except Exception:
                pass

        if applied == 0:
            return {"status": "error", "message": "Could not locate any target lines to replace. The AI-generated original line may not match the source exactly."}

        # Rebuild content from lines (use content_str if substring replace was used)
        final_content = content_str if applied > 0 and "content_str" in dir() else "".join(lines)
        final_content = "".join(lines)

        # Write atomically via temp file to avoid uvicorn reload mid-write
        import tempfile
        dir_name = os.path.dirname(file_path)
        with tempfile.NamedTemporaryFile("w", dir=dir_name, delete=False,
                                         suffix=".tmp", encoding="utf-8") as tmp:
            tmp.write(final_content)
            tmp_path = tmp.name
        os.replace(tmp_path, file_path)

        return {
            "status": "success",
            "message": f"Applied {applied} change(s) to {os.path.basename(file_path)}"
        }

    except Exception as e:
        return {"status": "error", "message": str(e)}


# =========================
# 🔌 WEBSOCKET (LIVE LOGS)
# =========================
@app.websocket("/ws/logs")
async def ws_logs(ws: WebSocket):
    await ws.accept()
    print("✅ WebSocket connected")

    # Send only the LAST 50 logs on connect (not all history)
    recent_logs = logs[-50:] if len(logs) > 50 else logs
    for log in recent_logs:
        try:
            await ws.send_text(json.dumps({"log": log}))
        except Exception:
            return

    last = len(logs)

    while True:
        try:
            current_len = len(logs)
            
            # If logs were cleared via the UI, reset our tracker
            if current_len < last:
                last = 0
                
            if current_len > last:
                for i in range(last, current_len):
                    log = logs[i]
                    response = {"log": log}
                    await ws.send_text(json.dumps(response))

                last = current_len

            await asyncio.sleep(0.5)

        except Exception as e:
            print("❌ WebSocket error:", str(e))
            break