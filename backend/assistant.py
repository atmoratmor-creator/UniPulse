from collections import Counter
from datetime import datetime
import re

from .auth import ROLES
from .certificates import CERTIFICATE_STATUSES
from .engine import TOPIC, classify, route
from .workflow import STATUSES, allowed, case_status, case_view, group_kind, suggested_role

ENROLLMENT_CERTIFICATE = (r"справк\w* (?:об обучен|с места учеб|(?:о том,\s*)?что .{0,18}(?:учусь|обучаюсь|учится))"
                          r"|подтверждени\w+ обучен|(?:certificate of|proof of) enrol(?:l)?ment|enrol(?:l)?ment certificate")


def recommendation(state, kind):
    role = suggested_role(state, kind)
    department, action = route(state, kind)
    if kind == "documents":
        department = ROLES["dean"]
    return {"theme": TOPIC[kind][1], "role": role, "recipient": ROLES[role],
            "department": department, "action": action}


def guide_student(state, message):
    value = message.strip()
    if re.fullmatch(r"(?:привет|здравствуйте|добрый день|помощь|hi|hello|help)[!.\s]*", value, re.I):
        return {"text": "Опишите вашу задачу. Я помогу понять, куда её направить и какие сведения указать."}
    stamp = datetime.now().isoformat(timespec="minutes")
    draft = {"id": "assistant", "text": value, "building": "", "room": "", "at": stamp,
             "precise": True, "raw_time": stamp, "channel": ""}
    [report], _, mode = classify([draft])
    kind = report["kinds"]
    result = recommendation(state, kind)
    if kind == "documents" and re.search(ENROLLMENT_CERTIFICATE, value.replace("ё", "е"), re.I):
        return {"text": "Справки об обучении проверяет деканат. В разделе «Справки» заполните имя, фамилию, отчество при наличии, группу и тип справки.",
                "route": result, "link": "#certificates", "label": "Заказать справку", "mode": mode}
    if kind == "other":
        return {"text": "Пока не хватает сведений для точного маршрута. Напишите, что нужно сделать или что перестало работать.",
                "link": "#submit", "label": "Подать обращение", "mode": mode}
    hints = {"network": "Укажите корпус, аудиторию и время сбоя.",
             "platform": "Укажите, при каком действии появляется ошибка. Пароль указывать не нужно.",
             "computer": "Укажите аудиторию и что происходит при запуске компьютера.",
             "schedule": "Укажите группу, предмет и дату занятия.",
             "payment": "Укажите, о какой выплате и за какой период речь.",
             "social": "Кратко опишите, какая помощь вам нужна."}
    return {"text": f"Предлагаемый маршрут — {result['recipient']}. " + hints.get(kind, "Добавьте детали, которые помогут разобраться."),
            "link": "#submit", "label": "Открыть форму", "route": result, "mode": mode}


def department_stats(state, role):
    groups = [group for group in state["groups"] if allowed(state, group, role)]
    statuses = Counter(case_status(group) for group in groups)
    themes = Counter(TOPIC[group_kind(state, group)][1] for group in groups)
    certificates = Counter(entry["status"] for entry in state.get("certificates", [])) if role in {"admin", "dean"} else None
    return {
        "role": role, "name": ROLES[role], "total": len(groups), "messages": sum(len(group["members"]) for group in groups),
        "statuses": [{"id": code, "label": title, "count": statuses[code]} for code, title in STATUSES.items()],
        "themes": [{"label": name, "count": count} for name, count in themes.most_common()],
        "certificates": ([{"id": code, "label": title, "count": certificates[code]}
                          for code, title in CERTIFICATE_STATUSES.items()] if certificates is not None else None),
    }


def guide_staff(state, role, message, group=None):
    value = message.casefold()
    if group:
        case = case_view(state, group)
        kind = group_kind(state, group)
        result = recommendation(state, kind)
        cause = f"По теме «{result['theme']}» рекомендована роль «{result['recipient']}»."
        if case["delegated"]:
            cause += " Текущего исполнителя назначил администратор."
            if group.get("assignments"):
                cause += f" Причина передачи: {group['assignments'][-1]['reason']}."
        return {"text": f"Карточка «{case['title']}» сейчас у роли «{case['recipient_label']}». "
                        f"{cause} Статус — «{case['status_label']}». {result['action']}",
                "route": result}
    facts = department_stats(state, role)
    if re.search(r"стар|давно|сроч|oldest|longest|urgent", value):
        groups = [item for item in state["groups"] if allowed(state, item, role)
                  and case_status(item) in {"new", "review", "active"}]
        if not groups:
            return {"text": "В вашей очереди нет открытых карточек."}
        oldest = min((case_view(state, item) for item in groups), key=lambda item: item["first"] or "9999")
        return {"text": f"Дольше всего открыта карточка «{oldest['title']}». Статус — «{oldest['status_label']}».",
                "case": oldest["id"], "label": "Открыть карточку"}
    counts = dict((item["id"], item["count"]) for item in facts["statuses"])
    result = {"text": f"В вашей очереди {facts['total']} карточек. Принято: {counts['new']}, на проверке: {counts['review']}, "
                      f"в работе: {counts['active']}, решено: {counts['resolved']}.",
              "link": "#statistics", "label": "Статистика подразделения"}
    if facts["certificates"] is not None and re.search(r"справ|certificate", value):
        total = sum(item["count"] for item in facts["certificates"] if item["id"] in {"new", "review"})
        result = {"text": f"Запросов справок, ожидающих решения: {total}.", "link": "#certificates", "label": "Очередь справок"}
    elif re.search(r"(?:куда|кому).*(?:переда|направ|назнач)|(?:where|who).*(?:assign|send|route)", value):
        guidance = guide_student(state, message)
        if guidance.get("route"):
            route = guidance["route"]
            result = {"text": f"По теме «{route['theme']}» предлагаю передать задачу роли «{route['recipient']}». {route['action']}",
                      "route": route}
    return result
