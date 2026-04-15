import requests
import os
import json
from dotenv import load_dotenv
from backend.rag import search_codebase, analyze_error
from backend.logger import logger
from backend import token_ledger

load_dotenv()


def _resolve_file_path(file_path: str, file_name: str) -> str:
    """Resolve absolute path — handles relative paths and walks project tree."""
    if file_path and os.path.exists(file_path):
        return file_path
    cwd_path = os.path.join(os.getcwd(), file_path or "")
    if os.path.exists(cwd_path):
        return cwd_path
    if file_name and file_name != "Unknown":
        for root, _, files in os.walk(os.getcwd()):
            if any(s in root for s in [".git", "__pycache__", ".venv", "node_modules", ".chroma_db"]):
                continue
            if file_name in files:
                return os.path.join(root, file_name)
    return ""


def _get_full_function_context(file_path: str, line_num: int) -> tuple:
    """
    Extract the full function containing the error line.
    Returns (context_code, func_start_line).
    """
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            all_lines = f.readlines()

        total = len(all_lines)
        idx   = line_num - 1  # 0-based

        # Walk backwards to find enclosing def/async def/class
        func_start = max(0, idx - 20)
        for i in range(idx, -1, -1):
            stripped = all_lines[i].lstrip()
            if stripped.startswith(("def ", "async def ", "class ")):
                func_start = i
                break

        # Walk forwards to find end of function
        base_indent = len(all_lines[func_start]) - len(all_lines[func_start].lstrip())
        func_end = min(total, idx + 40)
        for i in range(func_start + 1, total):
            stripped   = all_lines[i].lstrip()
            cur_indent = len(all_lines[i]) - len(stripped)
            if stripped and cur_indent <= base_indent and stripped.startswith(("def ", "async def ", "class ")):
                func_end = i
                break

        context_lines = []
        for i in range(func_start, func_end):
            marker = ">>>" if i == idx else "   "
            context_lines.append(f"{marker} {i + 1}: {all_lines[i].rstrip()}")

        return "\n".join(context_lines), func_start + 1

    except Exception:
        return "", line_num


def analyze_log(log_message: str, log_level: str = "ERROR", file_info: dict = None):
    """Analyze a log using AI and return structured JSON for UI + auto-fix."""
    try:
        file_info    = file_info or {}
        file_name    = file_info.get("file", "Unknown")
        file_path    = file_info.get("file_path", "")
        line         = file_info.get("line", "Unknown")
        code_snippet = file_info.get("code_snippet", "")

        logger.info(f"🔍 Analyzing log: {log_message}")

        resolved_path = _resolve_file_path(file_path, file_name)

        context_code    = ""
        func_start_line = line
        if resolved_path and line != "Unknown":
            try:
                context_code, func_start_line = _get_full_function_context(resolved_path, int(line))
            except Exception:
                pass

        search_results = search_codebase(log_message, results_count=3)
        relevant_code  = ""
        if search_results.get("status") == "success":
            for result in search_results.get("results", [])[:2]:
                rpath = result.get("file_path", "")
                if rpath and os.path.basename(rpath) != file_name:
                    relevant_code += f"\n\nFile: {rpath}\n{result.get('preview', '')}"

        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            logger.warning("⚠️ No API key, using fallback")
            return fallback_response(file_name, line, reason="No OPENAI_API_KEY found")

        is_error = log_level.upper() == "ERROR"

        if is_error:
            # ── Error path: find root cause + generate fix ────────────────────
            prompt = f"""You are a senior software engineer performing a precise code fix.

Analyze the error below and return a JSON object with these exact keys:
- status      : always "error"
- root_cause  : string — concise explanation of what caused the error
- fix         : string — step-by-step explanation of the fix
- file        : string — filename only (e.g. sample_app.py)
- file_path   : string — full file path
- line        : string — error line number
- changes     : array of objects, each with:
    - original : the EXACT verbatim line from the function context that must change
                 (no >>> prefix, no line number prefix, preserve all whitespace)
    - fixed    : the corrected replacement line (same indentation as original)
                 use empty string to delete a line
- code_block  : string — the full corrected function after applying the fix

ERROR LEVEL : {log_level}
MESSAGE     : {log_message}
FILE        : {file_name}
FILE PATH   : {resolved_path or file_path}
ERROR LINE  : {line}
CODE AT LINE: {code_snippet or "Not available"}

FULL FUNCTION CONTEXT (>>> marks the error line):
{context_code or "Not available"}

ADDITIONAL CODEBASE CONTEXT:
{relevant_code or "None"}

Rules for changes[]:
1. original must be copied VERBATIM from the function context — exact spaces, no markers.
2. fixed must have the same leading indentation as original.
3. List every line that needs to change (1, 2, or 3 entries is normal).
4. Do not include unchanged lines in changes[].
"""
        else:
            # ── Healthy path: code quality review, no fix needed ──────────────
            prompt = f"""You are a senior software engineer doing a code quality review.

This log is INFO or WARNING level — no crash or exception occurred.
Do NOT invent errors or suggest the code is broken.

Review the code context and return a JSON object with these exact keys:
- status       : always "healthy"
- summary      : string — one sentence confirming no issue was observed
- suggestions  : array of strings — 2 to 4 actionable code quality / observability improvements
                 (e.g. add input validation, improve log detail, handle edge case, add metric)
- file         : string — filename only
- file_path    : string — full file path
- line         : string — line number
- changes      : empty array []
- code_block   : string — optionally improved version of the function (or same if no change needed)

LOG LEVEL   : {log_level}
MESSAGE     : {log_message}
FILE        : {file_name}
FILE PATH   : {resolved_path or file_path}
LINE        : {line}
CODE AT LINE: {code_snippet or "Not available"}

FULL FUNCTION CONTEXT:
{context_code or "Not available"}
"""

        try:
            response = None
            last_err  = None
            for attempt in range(3):  # retry up to 3 times
                try:
                    response = requests.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json"
                        },
                        json={
                            "model": "gpt-4o-mini",
                            "messages": [{"role": "user", "content": prompt}],
                            "max_tokens": 1500,
                            "temperature": 0.1,
                            "response_format": {"type": "json_object"}
                        },
                        timeout=90  # increased from 30s
                    )
                    break  # success — exit retry loop
                except requests.exceptions.Timeout:
                    last_err = f"Timeout on attempt {attempt + 1}"
                    logger.warning(f"⚠️ OpenAI timeout (attempt {attempt + 1}/3), retrying...")
                except Exception as e:
                    last_err = str(e)
                    break  # non-timeout error — don't retry

            if response is None:
                logger.error(f"❌ API call failed after retries: {last_err}")
                return fallback_response(file_name, line, reason=f"API call failed: {last_err}")

        except Exception as e:
            logger.error(f"❌ API call failed: {str(e)}")
            return fallback_response(file_name, line, reason=f"API call failed: {str(e)}")

        if response.status_code != 200:
            logger.error(f"❌ AI failed: {response.text}")
            return fallback_response(file_name, line, reason=f"OpenAI API Error {response.status_code}: {response.text}")

        content = response.json().get("choices", [{}])[0].get("message", {}).get("content", "")

        # Record token usage
        usage = response.json().get("usage", {})
        token_usage = token_ledger.record(
            source="analyze",
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0)
        )

        if not content:
            logger.warning("⚠️ Empty AI response")
            return fallback_response(file_name, line, reason="Received empty response from OpenAI")

        try:
            parsed = json.loads(content)
        except Exception as e:
            logger.warning(f"⚠️ JSON parse failed: {e}\nContent: {content}")
            return fallback_response(file_name, line, reason=f"JSON parse error: {e}")

        # Ensure required keys
        parsed.setdefault("status",      "error" if is_error else "healthy")
        parsed.setdefault("file",        file_name)
        parsed.setdefault("line",        str(line))
        parsed.setdefault("changes",     [])
        parsed.setdefault("code_block",  "")
        parsed.setdefault("code_snippet", code_snippet or "")
        parsed["file_path"] = resolved_path or file_path

        if is_error:
            parsed.setdefault("root_cause", "Not provided")
            parsed.setdefault("fix",        "Not provided")
        else:
            parsed.setdefault("summary",     "No issues observed in this log entry.")
            parsed.setdefault("suggestions", [])

        logger.info("✅ AI analysis success")
        return {
            "status":      "success",
            "analysis":    json.dumps(parsed),
            "token_usage": token_usage
        }

    except Exception as e:
        logger.error(f"❌ Analysis crashed: {str(e)}")
        return fallback_response(file_name, line, reason=f"Internal agent crash: {str(e)}")


def fallback_response(file_name, line, reason="Unknown"):
    fallback = {
        "status":     "fallback",
        "root_cause": f"Unable to determine exact issue. Reason: {reason}",
        "fix":        "Check logs, validate inputs, and review recent changes",
        "file":       file_name,
        "line":       str(line),
        "changes":    [],
        "code_block": "# Could not auto-generate fix"
    }
    return {"status": "success", "analysis": json.dumps(fallback)}


def analyze_error_log(error_message: str, stack_trace: str = None):
    try:
        logger.info(f"🔍 Analyzing error: {error_message}")
        search_query = f"{error_message} {stack_trace or ''}"
        results = search_codebase(search_query, results_count=3)
        return {
            "error":        error_message,
            "related_files": results.get("results", []),
            "analysis_timestamp": None
        }
    except Exception as e:
        logger.error(f"❌ Error analysis failed: {str(e)}")
        return {"error": error_message, "status": "failed", "message": str(e)}


def get_tools():
    return {
        "search_codebase": search_codebase,
        "analyze_error":   analyze_error,
        "analyze_log":     analyze_log
    }
