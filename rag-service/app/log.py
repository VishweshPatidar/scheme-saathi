"""One JSON object per log line, so logs are easy to search and parse later (weekly report, Phase 6).

Uses only the standard library: a custom Formatter is enough, so no logging library is needed.
"""

import json
import logging
import sys
from datetime import datetime, timezone

# Fields every LogRecord has; anything else passed via logger.info(..., extra={...}) is added to the JSON.
# "color_message" is uvicorn's copy of the message with terminal colour codes; it is noise in JSON.
_STANDARD_FIELDS = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "color_message"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key, value in vars(record).items():
            if key not in _STANDARD_FIELDS and not key.startswith("_"):
                entry[key] = value
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        # ensure_ascii=False keeps Hindi text readable in the logs; default=str handles dates, UUIDs, etc.
        return json.dumps(entry, ensure_ascii=False, default=str)


def setup_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # uvicorn adds its own text handlers; route its logs through the JSON handler instead.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).handlers[:] = []
        logging.getLogger(name).propagate = True
