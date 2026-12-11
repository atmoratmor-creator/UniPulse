from .auth import ROLES
from .clarifications import author_question
from .engine import TOPIC, describe_group, route, view_report


STATUSES = {"new": "Принято", "review": "На проверке", "active": "В работе", "resolved": "Решено",
            "declined": "Отклонено"}
TRANSITIONS = {"new": ("review",), "review": ("active", "declined"), "active": ("resolved",),
               "resolved": ("active",), "declined": ("review",)}
DECLINE_REASONS = {
    "unconfirmed": "Проблема не подтвердилась при проверке.",
    "incomplete": "Для проверки пока недостаточно сведений.",
    "outside_scope": "Вопрос находится вне ответственности университета.",
}
ROLE_BY_KIND = {
    "network": "it", "platform": "it", "projector": "it", "computer": "it",
    "social": "social", "ideas": "social", "payment": "finance",
    "documents": "dean", "library": "academic", "schedule": "academic", "science": "academic",
    "climate": "operations", "dorm": "operations", "leak": "operations",
    "power": "operations", "dining": "operations", "facilities": "operations",
}


def case_status(group):
    return group.get("status", "new")


def group_kind(state, group):
    return view_report(state, group["members"][0])["kinds"]


def group_role(state, group):
    if override := group.get("assigned_role"):
        return override
    kind = group_kind(state, group)
    return suggested_role(state, kind)


def suggested_role(state, kind):
    department, _ = route(state, kind)
    return ROLE_BY_KIND.get(kind, "admin") if department != "Ручная маршрутизация" or kind == "documents" else "admin"


def allowed(state, group, role):
    return role == "admin" or group_role(state, group) == role


def move(group, next_status, timestamp, role, note="", reason=""):
    if next_status not in TRANSITIONS[case_status(group)]:
        raise ValueError("Статус уже изменился. Откройте карточку заново.")
    if next_status == "declined" and reason not in DECLINE_REASONS:
        raise ValueError("Укажите причину отклонения.")
    group["status"] = next_status
    event = {"status": next_status, "at": timestamp, "role": role}
    if note:
        event["note"] = note
    if next_status == "declined":
        event["reason"] = DECLINE_REASONS[reason]
    group.setdefault("events", []).append(event)


def resolution_round(group):
    events = group.get("events", [])
    return f"{group['id']}:{len(events)}" if events and case_status(group) == "resolved" else None


def response_for(report, stage):
    if not stage:
        return None
    return next((item for item in report.get("resolution_feedback", []) if item["round"] == stage), None)


def case_view(state, group, sources=False):
    code = case_status(group)
    events = group.get("events", [])
    assignments = group.get("assignments", [])
    recipient = group_role(state, group)
    view = describe_group(state, group, sources)
    dates = [row[-1]["at"] for row in (events, assignments) if row]
    if view["last"]:
        dates.append(view["last"])
    return {
        **view, "status": code, "status_label": STATUSES[code],
        "recipient": recipient, "recipient_label": ROLES[recipient], "delegated": bool(group.get("assigned_role")),
        "updated": max(dates, default=None),
        **({"actions": list(TRANSITIONS[code]), "events": events,
            "assignments": assignments,
            "feedback": [{**feedback, "source": state["reports"][index]["id"]}
                         for index in group["members"]
                         if (feedback := response_for(state["reports"][index], resolution_round(group)))]}
           if sources else {}),
    }


def report_targets(state):
    groups = {member: group for group in state["groups"] for member in group["members"]}
    questions = {row["report"]: row for row in state["questions"] if not row["decision"]}
    return groups, questions


def notification_targets(state):
    groups, questions = report_targets(state)
    result = {}
    for report in state["reports"]:
        if not report.get("request_id"):
            continue
        index = report["index"]
        group, question = groups.get(index), questions.get(index)
        role = group_role(state, group) if group else "admin"
        kind = group_kind(state, group) if group else report["kinds"]
        transfer = group["assignments"][-1] if group and group.get("assignments") else None
        if not transfer or index >= transfer.get("prior_reports", len(state["reports"])):
            result[report["id"]] = {
                "id": report["id"], "role": role, "recipient": ROLES[role],
                "title": "Подтверждение сбоя" if report.get("confirmation") else TOPIC[kind][2],
                "date": report.get("received_at") or report["at"],
                "group": group["id"] if group else None, "question": question["id"] if question else None,
            }
        feedback = response_for(report, resolution_round(group)) if group else None
        if feedback and feedback["answer"] == "still_broken":
            identifier = "feedback-" + report["id"] + "-" + feedback["round"].replace(":", "-")
            result[identifier] = {"id": identifier, "role": role, "recipient": ROLES[role],
                                  "title": "Сбой сохраняется после решения", "date": feedback["at"],
                                  "group": group["id"], "question": None}
        if question and (answer := question.get("author_response")):
            identifier = f"clarification-{report['id']}-{answer['revision']}"
            result[identifier] = {"id": identifier, "role": "admin", "recipient": ROLES["admin"],
                                  "title": "Студент ответил на уточнение", "date": answer["at"],
                                  "group": None, "question": question["id"]}
    for entry in state.get("certificates", []):
        result[entry["id"]] = {
            "id": entry["id"], "role": "dean", "recipient": ROLES["dean"],
            "title": "Запрос справки об обучении", "date": entry["created"], "certificate": entry["id"],
            "group": None, "question": None,
        }
    for group in state["groups"]:
        if not group.get("assignments"):
            continue
        event = group["assignments"][-1]
        role = group_role(state, group)
        identifier = f"assignment-{group['id']}-{len(group['assignments'])}"
        result[identifier] = {"id": identifier, "role": role, "recipient": ROLES[role],
                              "title": "Передана карточка: " + TOPIC[group_kind(state, group)][2],
                              "date": event["at"], "group": group["id"], "question": None}
    return result


def sync_notifications(connection, state):
    for item in notification_targets(state).values():
        connection.execute("""
            INSERT INTO notifications (appeal, role, created) VALUES (?, ?, ?)
            ON CONFLICT (appeal) DO UPDATE SET role = excluded.role, is_read = 0
            WHERE notifications.role <> excluded.role
        """, (item["id"], item["role"], item["date"]))


def inbox_items(connection, state, role):
    targets = notification_targets(state)
    rows = connection.execute("""
        SELECT appeal, is_read FROM notifications WHERE (? = 'admin' OR role = ?)
        ORDER BY created DESC, rowid DESC
    """, (role, role))
    return [targets[appeal] | {"read": bool(read)} for appeal, read in rows if appeal in targets]


def tracking_view(state, report, groups, questions):
    group = groups.get(report["index"])
    question = questions.get(report["index"])
    code = case_status(group) if group else "review"
    timeline = [{"status": "new", "label": STATUSES["new"], "at": report["received_at"]}]
    if group:
        for event in group.get("events", []):
            if event["at"] >= report["received_at"]:
                entry = {"status": event["status"], "label": STATUSES[event["status"]], "at": event["at"]}
                if reason := event.get("reason"):
                    entry["reason"] = reason
                timeline.append(entry)
    if code != timeline[-1]["status"]:
        timeline.append({"status": code, "label": STATUSES[code], "at": report["received_at"]})
    stage = resolution_round(group) if group else None
    feedback = response_for(report, stage)
    return {
        "id": report["id"], "theme": report["theme"], "title": TOPIC[report["kinds"]][2],
        "status": code, "status_label": STATUSES[code], "submitted": report["received_at"],
        "updated": timeline[-1]["at"], "timeline": timeline, "clarifying": bool(question),
        "clarification": author_question(question),
        "clarification_reviewed": not question and any(
            item["report"] == report["index"] and item.get("decision") and item.get("author_response")
            for item in state["questions"]
        ),
        "confirmation": bool(report.get("confirmation")),
        "followup": {"round": stage, "answer": feedback["answer"] if feedback else None} if stage else None,
    }
