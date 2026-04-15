import os
import requests
import json
import time
import threading

_loki_lock = threading.Lock()
_last_loki_ts = 0

def send_to_loki(log_entry):
    LOKI_URL = os.getenv("LOKI_URL")
    if not LOKI_URL:
        return

    # Run in background thread to avoid blocking the async event loop
    threading.Thread(target=_push_to_loki, args=(log_entry,), daemon=True).start()

def _push_to_loki(log_entry):
    global _last_loki_ts
    
    LOKI_URL = os.getenv("LOKI_URL")
    LOKI_USERNAME = os.getenv("LOKI_USERNAME")
    LOKI_PASSWORD = os.getenv("LOKI_PASSWORD")

    with _loki_lock:
        curr_ts = int(time.time() * 1e9)
        if curr_ts <= _last_loki_ts:
            curr_ts = _last_loki_ts + 1
        _last_loki_ts = curr_ts

    payload = {
        "streams": [
            {
                "stream": {"job": "ai-log-analyzer"},
                "values": [
                    [str(curr_ts), json.dumps(log_entry)]
                ]
            }
        ]
    }

    try:
        res = requests.post(
            LOKI_URL,
            auth=(LOKI_USERNAME, LOKI_PASSWORD),
            json=payload,
            timeout=5
        )
        if res.status_code != 204:
            with open("backend/loki_debug.log", "a") as f:
                f.write(f"⚠️ Loki Error {res.status_code}: {res.text}\n")
    except Exception as e:
        with open("backend/loki_debug.log", "a") as f:
            f.write(f"Loki exception: {str(e)}\n")