import re
from collections import Counter
from datetime import timedelta
from hashlib import sha256

from .engine import CAMPUS_BUILDINGS, TOPIC, building_name, classify, context_pair, semantic_pair, view_report
from .workflow import STATUSES, case_status


PUBLIC_THEMES = {"network", "platform", "projector", "computer", "climate",
                 "dorm", "leak", "power", "dining", "facilities"}
KNOWN_BUILDINGS = {
    "учебный корпус, б-р дудаева, 17": "Учебный корпус · б-р Дудаева",
    "столовая, б-р дудаева, 17": "Столовая · б-р Дудаева",
    "общежитие, ул. льва яшина, 31": "Общежитие · ул. Льва Яшина",
    "библиотека, ул. а. шерипова, 32": "Библиотека · ул. А. Шерипова",
    "пищеблок, ул. субры кишиевой (киевская), 33": "Пищеблок · ул. Субры Кишиевой",
}
UNKNOWN = "Место не указано"


def campus_location(report):
    building = building_name(report["building"])
    if building in CAMPUS_BUILDINGS or re.fullmatch(r"Корпус [1-9]\d?", building):
        return building
    return KNOWN_BUILDINGS.get(building.casefold(), UNKNOWN)


def published_time(report):
    stamp = report.get("received_at") or report.get("at")
    return stamp if stamp and not stamp.startswith("1900-") else None


def confirmable_case(state, group):
    if case_status(group) in {"resolved", "declined"} or not state.get("participation_salt"):
        return None
    anchor = view_report(state, group["members"][0])
    kind = anchor["kinds"]
    if kind not in PUBLIC_THEMES or anchor["historical"]:
        return None
    location = campus_location(anchor)
    title = TOPIC[kind][2]
    if kind == "platform":
        if not anchor["service"] or not anchor["symptom"]:
            return None
        prefix = "ошибка " if anchor["symptom"].isdigit() else ""
        title = f"{anchor['service']} · {prefix}{anchor['symptom']}"
        location = "Цифровой сервис"
        building = room = ""
    else:
        if (location == UNKNOWN or not re.fullmatch(r"\d{1,4}(?:-\d{1,3})?[а-яa-z]?", anchor["room"])
                or anchor["room_conflict"] or len(anchor["building_options"]) > 1):
            return None
        building, room = anchor["building"], anchor["room"]
        location += f" · ауд. {room}"
    token = sha256(f"{state['participation_salt']}:{group['id']}".encode("ascii")).hexdigest()[:36]
    return {"reference": token, "title": title, "scope": location, "building": building, "room": room,
            "anchor": anchor}


def confirmation_option(candidate):
    return {key: candidate[key] for key in ("reference", "title", "scope")}


def similar_cases(state, record):
    previous = [view_report(state, index) for index in range(len(state["reports"]))]
    reports, matrix, mode = classify([record], previous)
    incoming = reports[-1]
    ranked = []
    for group in state["groups"]:
        candidate = confirmable_case(state, group)
        if not candidate:
            continue
        anchor = candidate["anchor"]
        if not all(context_pair(incoming, previous[index]) for index in group["members"]):
            continue
        if not semantic_pair(incoming, anchor, matrix, mode):
            continue
        reason = ("Совпали сервис, симптом и время." if anchor["kinds"] == "platform"
                  else "Совпали место, характер сбоя и время.")
        ranked.append((float(matrix[incoming["index"], anchor["index"]]), {**confirmation_option(candidate), "reason": reason}))
    return [item for _, item in sorted(ranked, key=lambda pair: pair[0], reverse=True)[:3]]


def pulse(state, now, days, building):
    building = building_name(building)
    first = now.date() - timedelta(days=days - 1)
    last = now.date().isoformat()
    first_day = first.isoformat()
    available = set()
    selected = {}
    totals = Counter()
    daily = Counter()
    for index in range(len(state["reports"])):
        report = view_report(state, index)
        if report["kinds"] not in PUBLIC_THEMES:
            continue
        location = campus_location(report)
        available.add(location)
        stamp = published_time(report)
        if not stamp or not first_day <= stamp[:10] <= last:
            continue
        totals[location] += 1
        if not building or building == location:
            daily[stamp[:10]] += 1
            selected[index] = (location, stamp)

    updates, repeated = [], 0
    statuses = {code: 0 for code in STATUSES}
    for group in state["groups"]:
        members = [selected[index] for index in group["members"] if index in selected]
        anchor = view_report(state, group["members"][0])
        if not members or anchor["historical"]:
            continue
        places = {location for location, _ in members}
        code = case_status(group)
        statuses[code] += 1
        if code == "declined":
            continue
        repeated += len(members) > 1
        last_report = max(stamp for _, stamp in members)
        events = group.get("events", [])
        candidate = confirmable_case(state, group)
        updates.append({"title": TOPIC[anchor["kinds"]][2], "theme": TOPIC[anchor["kinds"]][1],
                        "location": next(iter(places)) if len(places) == 1 else "Несколько объектов",
                        "last": max(last_report, events[-1]["at"]) if events else last_report,
                        "count": len(members), "status": code, "status_label": STATUSES[code],
                        "confirmations": sum(bool(state["reports"][index].get("confirmation"))
                                             for index in group["members"] if index in selected),
                        "confirm": confirmation_option(candidate) if candidate else None})
    per_day = [(first + timedelta(days=index)).isoformat() for index in range(days)]
    return {
        "days": [{"day": day, "count": daily[day]} for day in per_day],
        "total": sum(daily.values()),
        "repeated": repeated, "statuses": statuses,
        "has_demo_history": bool(state.get("demo_history", {}).get("synthetic_sources")),
        "locations": sum(location != UNKNOWN and (not building or building == location) for location in totals),
        "buildings": [{"name": location, "count": totals[location]}
                      for location in (*CAMPUS_BUILDINGS, *sorted(
                          available.difference(CAMPUS_BUILDINGS), key=lambda value: (value == UNKNOWN, value)))],
        "updates": sorted(updates, key=lambda item: item["last"], reverse=True)[:18],
        "updated_at": now.isoformat(timespec="seconds"),
    }
