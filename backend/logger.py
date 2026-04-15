import logging
import json
from datetime import datetime, timedelta
import os
import traceback
from backend.tracing import get_trace_id
from backend.grafana_loki import send_to_loki

logs = []
LOG_FILE    = "backend/logs.jsonl"
LOG_ARCHIVE = "backend/logs_archive"
RETENTION_HOURS = 24


class JSONHandler(logging.Handler):

    def emit(self, record):
        actual_file  = record.pathname   # full path, not just filename
        actual_line  = record.lineno
        code_snippet = None

        if record.exc_info and record.exc_info[2] is not None:
            tb_frames = traceback.extract_tb(record.exc_info[2])

            if tb_frames:
                # ── Find the ROOT CAUSE frame ─────────────────────────────────
                # Strategy: walk ALL frames, skip stdlib/logger internals,
                # prefer the frame that is NOT a bare `raise` statement —
                # i.e. the frame where the bad expression actually lives.
                #
                # Example for `invalid_amount`:
                #   frame 1: bad_total = amount + (amount * 20)   ← root cause
                #   frame 2: raise ValueError(...)                ← NOT this one
                #
                # We pick the last project frame that is not a raise-only line.

                SKIP_DIRS = ("logging", "site-packages", "<frozen")

                project_frames = [
                    f for f in tb_frames
                    if not any(s in f.filename for s in SKIP_DIRS)
                ]

                chosen = None

                if project_frames:
                    # Prefer the deepest frame whose source line is NOT just a raise
                    for frame in reversed(project_frames):
                        src_line = (frame.line or "").strip()
                        if not src_line.startswith("raise "):
                            chosen = frame
                            break
                    # If every frame is a raise (unlikely), fall back to deepest
                    if chosen is None:
                        chosen = project_frames[-1]

                if chosen:
                    actual_file = chosen.filename
                    actual_line = chosen.lineno

                    # Read the exact source line from the file
                    try:
                        with open(actual_file, "r", encoding="utf-8") as f:
                            file_lines = f.readlines()
                            if 0 <= actual_line - 1 < len(file_lines):
                                code_snippet = file_lines[actual_line - 1].rstrip()
                    except Exception:
                        code_snippet = chosen.line  # fallback to traceback text

        log_entry = {
            "timestamp":    datetime.utcnow().isoformat(),
            "level":        record.levelname,
            "message":      record.getMessage(),
            "trace_id":     get_trace_id(),
            "file":         os.path.basename(actual_file),
            "file_path":    actual_file,
            "line":         actual_line,
            "function":     record.funcName,
            "code_snippet": code_snippet,
        }

        log_json = json.dumps(log_entry)
        logs.append(log_json)

        rotate_old_logs()
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(log_json + "\n")

        send_to_loki(log_entry)


def rotate_old_logs():
    if not os.path.exists(LOG_FILE):
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        return
    if not os.path.exists(LOG_ARCHIVE):
        os.makedirs(LOG_ARCHIVE, exist_ok=True)
    try:
        mod_time     = os.path.getmtime(LOG_FILE)
        mod_datetime = datetime.fromtimestamp(mod_time)
        if datetime.now() - mod_datetime > timedelta(hours=RETENTION_HOURS):
            archive_name = f"{LOG_ARCHIVE}/logs_{mod_datetime.strftime('%Y%m%d_%H%M%S')}.jsonl"
            try:
                os.rename(LOG_FILE, archive_name)
                open(LOG_FILE, "w").close()
            except Exception:
                pass
    except Exception:
        pass


def load_old_logs():
    try:
        if os.path.exists(LOG_FILE):
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        logs.append(line.strip())
    except Exception as e:
        print(f"Error loading old logs: {e}")


logger = logging.getLogger("app_logger")
logger.setLevel(logging.INFO)
logger.addHandler(JSONHandler())
