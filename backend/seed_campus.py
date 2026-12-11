"""Add the Campus examples to an existing UniPulse demo database."""

from datetime import datetime, timedelta

from .demo_history import STAGES, VERSION
from .engine import analyze
from .main import LOCAL_TIME, database, persist, workspace_state
from .workflow import move


# How many minutes ago it happened, room, example report, current case status.
EXAMPLES = (
    (288, "214", "В аудитории 214 пропал Wi-Fi. Ноутбуки не подключаются к сети.", "active"),
    (278, "214", "В кабинете 214 не работает интернет, у всей группы страницы не открываются.", "active"),
    (273, "214", "В аудитории 214 ноутбуки потеряли подключение к сети Wi-Fi.", "active"),
    (825, "108", "Проектор в аудитории 108 включается, но изображение не появляется.", "review"),
    (1685, "120", "В коридоре у аудитории 120 не горит свет.", "resolved"),
    (3310, "103", "Течёт кран возле кабинета 103, на полу лужа.", "resolved"),
    (190, "307", "В аудитории 307 холодно. Батареи еле тёплые.", "new"),
    (2240, "204", "В аудитории 204 компьютер не включается.", "active"),
    (4780, "109", "Розетка в аудитории 109 не работает, ноутбук не заряжается.", "declined"),
)


def add_campus_examples(state, reference):
    existing_ids = {report["id"] for report in state["reports"]}
    records, statuses = [], {}
    for number, (minutes_ago, room, text, status) in enumerate(EXAMPLES, start=1):
        identifier = f"DEMO-CAMPUS-{number:02d}"
        if identifier in existing_ids:
            continue
        stamp = (reference - timedelta(minutes=minutes_ago)).isoformat(timespec="minutes")
        records.append({"id": identifier, "text": text, "building": "Кампус", "room": room,
                        "at": stamp, "raw_time": stamp, "received_at": stamp,
                        "precise": True, "channel": "Демонстрационные данные"})
        statuses[identifier] = status
    if not records:
        return 0

    demo = analyze(records, state["departments"])
    if demo["questions"]:
        raise ValueError("The Campus examples should form complete cases without clarifications.")
    offset = len(state["reports"])
    groups = []
    for group in demo["groups"]:
        members = [demo["reports"][index] for index in group["members"]]
        current = max(datetime.fromisoformat(report["at"]) for report in members)
        for step, status in enumerate(STAGES[statuses[members[0]["id"]]], start=1):
            stamp = (current + timedelta(minutes=25 * step)).isoformat(timespec="seconds")
            move(group, status, stamp, "demo", reason="unconfirmed" if status == "declined" else "")
        group["members"] = [offset + index for index in group["members"]]
        group["id"] = f"g-{group['members'][0]}"
        groups.append(group)
    state["reports"].extend(report | {"index": offset + report["index"]} for report in demo["reports"])
    state["groups"].extend(groups)
    history = state.setdefault("demo_history", {"version": VERSION, "synthetic_sources": 0})
    history["synthetic_sources"] += len(records)
    if not state["mode"]:
        state["mode"] = demo["mode"]
    return len(records)


if __name__ == "__main__":
    reference = datetime.now(LOCAL_TIME).replace(tzinfo=None)
    with database(write=True) as connection:
        state = workspace_state(connection)
        count = add_campus_examples(state, reference)
        if count:
            persist(connection, state)
    print(f"Campus demo reports added: {count}")
