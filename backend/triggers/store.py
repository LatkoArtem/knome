"""
Pending message queue with per-user daily cap.
In memory: a restart loses the queue and the counters.
"""
from collections import defaultdict, deque
from datetime import date

MAX_PER_DAY = 2

# {user_id: deque of {text, trigger_type, ts}}
_pending: dict[str, deque] = defaultdict(deque)

# {user_id: (day, types already sent that day)}
_sent: dict[str, tuple[date, set[str]]] = {}


def enqueue(user_id: str, text: str, trigger_type: str) -> bool:
    """Queue a proactive message. Returns False if this type was already sent today or the daily cap is reached."""
    day, types = _sent.get(user_id, (None, set()))
    if day != date.today():
        types = set()
    if trigger_type in types or len(types) >= MAX_PER_DAY:
        return False
    _sent[user_id] = (date.today(), types | {trigger_type})
    _pending[user_id].append({"text": text, "trigger_type": trigger_type})
    return True


def pop_pending(user_id: str) -> list[dict]:
    """Drain all pending messages for a user."""
    msgs = list(_pending[user_id])
    _pending[user_id].clear()
    return msgs
