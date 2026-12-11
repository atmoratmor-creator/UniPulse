from datetime import datetime, timedelta
from random import Random

from .workflow import move


VERSION = 1
OUTCOMES = ("new", "review", "active", "resolved", "declined")
STAGES = {
    "new": (), "review": ("review",), "active": ("review", "active"),
    "resolved": ("review", "active", "resolved"), "declined": ("review", "declined"),
}


def weights(hours):
    if hours < 12:
        return (44, 24, 22, 7, 3)
    if hours < 72:
        return (22, 26, 33, 13, 6)
    if hours < 168:
        return (13, 19, 28, 32, 8)
    return (8, 12, 20, 49, 11)


def prefill_demo_history(state, records, reference):
    """Attach simulated workflow events to untouched, seeded cards."""
    evidence = {(row["id"], row["text"], row["at"]) for row in records}
    synthetic_indexes = {row["index"] for row in state["reports"] if not row.get("request_id")
                         and (row["id"], row["text"], row["at"]) in evidence}
    human_groups = {q["decision"]["group"] for q in state["questions"] if q["decision"]}
    pending_anchors = {anchor for q in state["questions"] if not q["decision"]
                       for choice in q["choices"] for anchor in choice["anchors"]}
    state["demo_history"] = {"version": VERSION, "synthetic_sources": len(synthetic_indexes)}

    for group in state["groups"]:
        if (not set(group["members"]).issubset(synthetic_indexes) or group["id"] in human_groups
                or group.get("status", "new") != "new" or group.get("events") or group.get("reviewed")):
            continue
        members = [state["reports"][index] for index in group["members"]]
        dated = [datetime.fromisoformat(row["at"]) for row in members
                 if row.get("at") and not row["at"].startswith("1900-")]
        if not dated:
            continue
        latest = max(dated)
        available = (reference - latest).total_seconds()
        if available < 60:
            continue
        rng = Random("unipulse-case-history:" + members[0]["id"])
        distribution = weights(available / 3600)
        if group["members"][0] in pending_anchors:
            distribution = (*distribution[:3], 0, 0)
        outcome = rng.choices(OUTCOMES, weights=distribution, k=1)[0]
        stages = STAGES[outcome]
        current = latest
        for index, status in enumerate(stages):
            remaining = (reference - current).total_seconds() / (len(stages) - index + 1)
            max_hours = {"review": 36, "active": 72, "resolved": 168, "declined": 30}
            seconds = min(remaining, max_hours[status] * 3600) * rng.uniform(.25, .98)
            current += timedelta(seconds=seconds)
            reason = rng.choice(("unconfirmed", "incomplete")) if status == "declined" else ""
            move(group, status, current.isoformat(timespec="seconds"), "demo", reason=reason)
