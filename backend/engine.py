import re
from datetime import datetime
from statistics import mean

from .semantics import similarities


# kind, theme, title, text signals, department in the CHGU case directory, next step
TOPICS = [
    ("network", "Сеть", "Перебои с интернетом", r"вай.?фай|wi[\s-]?fi|интернет|подключ\w* к сети|сеть|соединени\w+ пропал|\bvpn\b|\bвпн\b|сайты не открыва", "D12", "Проверить подключение и состояние сети в указанном месте."),
    ("projector", "Оборудование", "Проблемы с проектором", r"проектор|без слайдов|показать слайды|проекцион", "D12", "Проверить проектор и подключение источника изображения."),
    ("computer", "Оборудование", "Проблемы с компьютерами", r"монитор|микрофон|\bпк\b|компьютер\w* (?:не|выключ|перестал|слома)|(?:слома\w*|сбо\w*|проблем\w*|что-то) (?:с )?компьютер|черн\w+ экран", "D12", "Проверить оборудование в помещении."),
    ("climate", "Условия в корпусах", "Низкая температура в помещении", r"холод|замерза|батаре|отоплен|в куртках|сквозняк", "D02", "Проверить температуру, отопление и окна."),
    ("dorm", "Общежитие", "Бытовая проблема в общежитии", r"общежит|яшина", "D06", "Уточнить место и проверить состояние объекта."),
    ("leak", "Условия в корпусах", "Протечка или перебои с водой", r"\b(?:протеч|капа|кран|лужа|горяч\w+ вод|вода|течет)", "D02", "Осмотреть место и проверить источник протечки или перебоя."),
    ("power", "Условия в корпусах", "Освещение и электроснабжение", r"розетк|ламп|темно|свет\b|автомат выбил|зарядк|заряж", "D02", "Проверить электропитание и оборудование на месте."),
    ("dining", "Питание", "Обращения по работе столовой", r"столов|пищеблок|очередь на касс|обед|меню|блюд", "D09", "Уточнить объект и передать сигнал ответственному за питание."),
    ("facilities", "Условия в корпусах", "Состояние помещений", r"ступен|трещин|окно|двер|почин|стул|ремонт|сломал|сломана|сломан", "D02", "Осмотреть помещение и уточнить необходимый ремонт."),
    ("platform", "Цифровые сервисы", "Проблемы с доступом к сервису", r"[ue][\s-]?complex|юкомплекс|эиос|авторизац|парол|сайт не открыва|электронн\w+ форм|ошибк\w+ при входе", "D11", "Проверить доступность сервиса и повторяемость ошибки."),
    ("documents", "Документы", "Получение документов и справок", r"справк|академическ\w+ отпуск|восстановлен|перевод\w* между|перевод\w* на направлен", "D04", "Уточнить статус запроса и порядок получения документа."),
    ("payment", "Стипендии", "Вопросы по перечислению стипендий", r"стипенди|выплат|перечислен", "D13", "Проверить статус выплаты и период начисления."),
    ("social", "Социальная поддержка", "Обращение по социальной поддержке", r"социальн\w+ (?:поддержк|проблем|льгот|помощ)|материальн\w+ помощ|буллинг|травл|дискриминац|конфликт\w* (?:в группе|с одногрупп)|воспитательн", "D05", "Уточнить обстоятельства и передать ответственному за поддержку студентов."),
    ("library", "Библиотека", "Доступ к библиотечным ресурсам", r"библиотек|эбс|лань|ланью|учебник|электронн\w+ пособ", "D07", "Проверить наличие материала или условия доступа."),
    ("schedule", "Учебный процесс", "Вопросы по расписанию и занятиям", r"расписан|совпал\w* зачет|перенос\w* пар|сдвиг\w* занят|лабораторн", "D03", "Сверить расписание и уточнить информацию у учебного подразделения."),
    ("science", "Наука", "Обращения по научным мероприятиям", r"конференц|тезис|научн|семинар", "D08", "Проверить сроки и условия участия."),
    ("ideas", "Предложения", "Предложение по университетской среде", r"предлага|было бы|хочетс|хотелось бы|велопарков|инициатив", "D10", "Уточнить предложение и направить по профилю."),
    ("other", "Другое", "Обращение на ручную проверку", r"(?!)", "", "Уточнить суть обращения и выбрать подразделение."),
]
TOPIC = {topic[0]: topic for topic in TOPICS}
PRIORITY = ["social", "documents", "network", "projector", "computer", "payment", "library", "dorm",
            "platform", "schedule", "science", "ideas", "climate", "dining", "leak", "power", "facilities"]
LOCAL = {"network", "projector", "computer", "climate", "dorm", "leak", "power", "dining", "facilities"}
CAN_USE_BUILDING = {"dorm", "dining", "leak", "power", "facilities"}
TARGET_CATEGORY = {"projector": "equipment", "computer": "equipment", "leak": "facilities", "power": "facilities"}
ORDINAL = {"перв": "1", "втор": "2", "трет": "3", "четверт": "4", "пят": "5"}
CAMPUS_BUILDINGS = ("Корпус 1", "Корпус 2", "Корпус 3", "Кампус")
BUILDING_ALIASES = (
    ("2", r"\b(?:стар\w+[\s,]+главн\w+\s+корпус\w*|old main building)\b"),
    ("1", r"\b(?:главн\w+\s+корпус\w*|main building)\b"),
    ("Кампус", r"\b(?:кампус\w*|campus)\b"),
)
ROOM = r"\b(?:аудитор\w*|ауд\.?|кабинет\w*|каб\.?|(?:class)?room)\s*(?:[№#]\s*)?(\d{1,3}(?:[-–]\d{1,3})?[а-яa-z]?)(?!\w)"
BUILDING_NUMBER = r"\b(?:(?:учебн\w*\s+)?корпус\w*|building)\s*(?:[№#]\s*)?(\d{1,2})(?![\d-])"
PLATFORM_NAME = r"[ue][\s-]?complex|юкомплекс|\bэиос\b"
ACCESS_FAILURE = (r"не могу (?:войти|зайти)|не пускает|не открыва\w+|ошибк\w*\D{0,15}[45]\d{2}|сбой авторизац"
                  r"|(?:can['’]t|cannot|unable to) (?:open|access|sign in|log in)|won['’]t (?:open|load)|error \d{3}")
ENGLISH_SIGNALS = {
    "network": r"\binternet\b|\bwi[- ]?fi\b|\bvpn\b|connect to (?:the )?(?:network|wi[- ]?fi)",
    "projector": r"\bprojectors?\b|(?:show|display) (?:the )?slides",
    "computer": r"\b(?:computer|monitor|microphone)s?\b",
    "climate": r"\b(?:heating|radiator|cold|freezing)\b",
    "dorm": r"\b(?:dorm(?:itory)?|residence hall)\b",
    "leak": r"\b(?:leak(?:ing)?|water outage|no water|broken tap)\b",
    "power": r"\b(?:power outage|no power|power socket|lights? (?:are )?out)\b",
    "dining": r"\b(?:cafeteria|canteen|dining hall|food court)\b",
    "facilities": r"\b(?:broken (?:door|window|chair)|cracked wall|repair)\b",
    "platform": r"\b(?:password|sign[ -]?in|log[ -]?in|login|website (?:is )?down)\b",
    "documents": r"\b(?:certificate of enrol(?:l)?ment|enrol(?:l)?ment certificate|proof of enrol(?:l)?ment|academic leave)\b",
    "payment": r"\b(?:scholarship|stipend|payment)\b",
    "social": r"\b(?:bully(?:ing)?|harass(?:ment|ed)|discrimination|student support)\b",
    "library": r"\b(?:library|textbook)\b",
    "schedule": r"\b(?:timetable|schedule|class rescheduled)\b",
    "science": r"\b(?:conference|research seminar)\b",
    "ideas": r"\b(?:suggest(?:ion)?|i propose|bike rack)\b",
}
EXAMPLES = {
    "network": ("Ноутбуки перестали выходить в интернет, страницы не загружаются.",
                "Беспроводное подключение недоступно, устройства не соединяются с точкой доступа."),
    "projector": ("На стене пропало изображение с ноутбука, показать презентацию не смогли.",
                  "Преподаватель не может вывести изображение на большой экран в аудитории."),
    "computer": ("Один из настольных компьютеров не загружается, монитор остаётся чёрным.",),
    "social": ("Студенту нужна помощь: одногруппники систематически его оскорбляют.",
               "Семья оказалась в сложной ситуации, куда обратиться за поддержкой?"),
}


def normalized(text):
    return text.lower().replace("ё", "е").replace("–", "-")


def building_in(text):
    match = re.search(BUILDING_NUMBER, text)
    if match:
        return match.group(1)
    for word, number in ORDINAL.items():
        if re.search(fr"\b{word}\w*\s+корпус\w*", text):
            return number
    for key, pattern in BUILDING_ALIASES:
        if re.search(pattern, text):
            return key
    return ""


def building_name(raw):
    if not raw:
        return ""
    value = normalized(raw.strip())
    number = building_in(value) or (value if value.isdecimal() else "")
    if number == "Кампус":
        return number
    return f"Корпус {number}" if number else raw.strip()


def place(building, room, fallback=""):
    return " · ".join(part for part in (building, f"ауд. {room}" if room else "") if part) or fallback


def classify(items, existing=()):
    prompts = [(kind, example) for kind, _, title, _, _, action in TOPICS if kind != "other"
               for example in (title + ". " + action, *EXAMPLES.get(kind, ()))]
    texts = [row["text"] for row in (*existing, *items)]
    matrix, mode = similarities(texts + [example for _, example in prompts])
    reports = list(existing)
    for idx, row in enumerate(items, start=len(existing)):
        value = normalized(row["text"])
        building_csv = building_name(row["building"])
        building_text = building_name(building_in(value))
        room_match = re.search(ROOM, value) or re.search(r"\b(\d{3}|\d{1,2}-\d{2})(?:-й|-я|-ой)\b|\bв\s+(\d{1,2}-\d{2})\b", value)
        room_text = next((group for group in room_match.groups() if group), "") if room_match else ""
        room_csv = normalized(row["room"]).removeprefix("№").strip()
        explicit = next((kind for kind in PRIORITY
                         if re.search(TOPIC[kind][3], value) or re.search(ENGLISH_SIGNALS[kind], value)), "")
        if explicit == "documents" and re.search(PLATFORM_NAME, value) and re.search(ACCESS_FAILURE, value):
            explicit = "platform"
        scores = {}
        for offset, (topic, _) in enumerate(prompts, start=len(texts)):
            scores[topic] = max(scores.get(topic, -1), matrix[idx, offset])
        predicted, alternate = sorted(scores, key=scores.get, reverse=True)[:2]
        confident = scores[predicted] >= (.53 if mode == "model" else .42) and scores[predicted] - scores[alternate] >= .025
        kind = explicit or (predicted if confident else "other")
        # A report of a downstream service can still explicitly describe a local outage.
        service = ("UComplex" if re.search(TOPIC["platform"][3].split("|")[0] + r"|юкомплекс", value)
                   else "ЭИОС" if "эиос" in value else "")
        error = re.search(r"(?:ошибк\w*\D{0,18}|выдает\s+|error\s+)([45]\d{2})\b", value)
        symptom = error.group(1) if error and kind == "platform" else ""
        if kind == "platform" and not symptom:
            if re.search(r"вход|войти|парол|авторизац|sign[ -]?in|log[ -]?in|login|password", value):
                symptom = "вход"
            elif re.search(r"не открыва|недоступ|не грузит|страниц|unavailable|won['’]t (?:open|load)|cannot (?:open|access)", value):
                symptom = "доступность"
        reports.append({
            **row, "index": idx, "building": building_csv or building_text, "room": room_csv or room_text,
            "kinds": kind, "explicit": bool(explicit), "theme": TOPIC[kind][1],
            "source_building": row["building"], "building_options": list(dict.fromkeys(
                val for val in (building_csv, building_text) if val)),
            "room_conflict": bool(room_csv and room_text and room_csv != room_text),
            "service": service, "symptom": symptom,
            "historical": bool(re.search(
                r"уже восстанов|уже работает|на прошлой неделе|\bпозавчера\b|\bвчера\b|already (?:fixed|working)|\byesterday\b|last week", value)),
        })
    return reports, matrix, mode


def minutes(a, b):
    if not a["precise"] or not b["precise"]:
        return None
    if a["at"].startswith("1900") != b["at"].startswith("1900"):
        return None
    return abs((datetime.fromisoformat(a["at"]) - datetime.fromisoformat(b["at"])).total_seconds()) / 60


def context_pair(a, b, *, ignore=""):
    kind = a["kinds"]
    if a["historical"] or b["historical"] or kind != b["kinds"]:
        return False
    elapsed = minutes(a, b)
    if ignore != "time" and (elapsed is None or elapsed > (90 if kind in {"network", "platform"} else 150)):
        return False
    if kind == "platform":
        return bool(a["service"] and a["service"] == b["service"] and a["symptom"] and a["symptom"] == b["symptom"])
    if kind not in LOCAL or a["room_conflict"] or b["room_conflict"]:
        return False
    if ignore != "building":
        if not a["building"] or not b["building"]:
            return False
        if a["building"] != b["building"] and building_name(a["building"]) != building_name(b["building"]):
            return False
    if ignore != "room" and a["room"] != b["room"]:
        return False
    return bool(ignore == "room" or a["room"] or kind in CAN_USE_BUILDING)


def semantic_pair(a, b, matrix, mode):
    score = matrix[a["index"], b["index"]]
    # An explicit network, projector, heating, or service symptom can be phrased very differently.
    explicit_match = a["explicit"] and b["explicit"] and a["kinds"] in {"network", "projector", "climate", "platform"}
    return explicit_match or score >= (.60 if mode == "model" else .33)


def make_question(report, groups, matrix, mode):
    kind = report["kinds"]
    conflict = len(report["building_options"]) > 1
    field = ("building" if kind in LOCAL and (not report["building"] or conflict)
             else "room" if kind in LOCAL - CAN_USE_BUILDING and not report["room"] else "")
    if field and not report["historical"]:
        options = {}
        for group in groups:
            anchor = group[0]
            value = anchor[field]
            if (not value or (conflict and value not in report["building_options"])
                    or not all(context_pair(report, other, ignore=field)
                               and semantic_pair(report, other, matrix, mode) for other in group)):
                continue
            options.setdefault(value, []).append(anchor["index"])
        if options:
            label = "В каком корпусе возникла проблема?" if field == "building" else "В какой аудитории возникла проблема?"
            if conflict:
                label = "Какой корпус указан верно?"
            return {"field": field, "label": label,
                    "choices": [{"value": value, "anchors": anchors} for value, anchors in options.items()]}
    if (kind == "platform" and not report["historical"] and report["service"]
            and not report["symptom"].isdigit() and report["building"] and report["room"]):
        as_network = {**report, "kinds": "network"}
        anchors = [group[0]["index"] for group in groups
                   if group[0]["kinds"] == "network" and all(context_pair(as_network, other) for other in group)]
        if anchors and not re.search(r"в других|остальные|дома|at home|other sites (?:worked|were)", normalized(report["text"])):
            return {"field": "connectivity", "label": "В тот момент другие сайты в этой аудитории открывались?",
                    "choices": [{"value": "Другие сайты не открывались", "anchors": anchors},
                                {"value": "Другие сайты открывались", "anchors": []}]}
    return None


def needs_context(report):
    kind = report["kinds"]
    return kind == "platform" or (kind in LOCAL and (not report["building"]
           or len(report["building_options"]) > 1 or (not report["room"] and kind not in CAN_USE_BUILDING)))


def analyze(items, departments, previous=None):
    existing = previous["reports"] if previous else []
    reports, matrix, mode = classify(items, existing)
    prior_groups = {group["id"]: group for group in previous["groups"]} if previous else {}
    groups = [[view_report(previous, member) for member in group["members"]]
              for group in prior_groups.values() if group.get("status") not in {"resolved", "declined"}]
    questions = [dict(question) for question in previous["questions"]] if previous else []
    deferred = []
    for report in sorted(reports[len(existing):], key=lambda row: (row["at"] or "", row["index"])):
        if needs_context(report):
            deferred.append(report)
            continue
        merge(report, groups, matrix, mode)
    for report in deferred:
        if report["kinds"] == "platform" and report["symptom"].isdigit():
            merge(report, groups, matrix, mode)
    for report in deferred:
        if report["kinds"] == "platform" and report["symptom"].isdigit():
            continue
        question = make_question(report, groups, matrix, mode)
        if question:
            questions.append(question_card(report, question))
        else:
            merge(report, groups, matrix, mode)
    if previous:
        old_count = len(previous["questions"])
        for question in questions[:old_count]:
            if not question["decision"]:
                updated = make_question(reports[question["report"]], groups, matrix, mode)
                if updated:
                    question.update(updated)
        # A previously isolated report can become actionable when a fresh neighbor arrives.
        decided = {q["report"] for q in questions if q["decision"]}
        new_groups = [group for group in groups if any(row["index"] >= len(existing) for row in group)]
        for group in groups[:]:
            report = group[0]
            index = report["index"]
            if (len(group) != 1 or index >= len(existing) or index in decided
                    or prior_groups[f"g-{index}"]["reviewed"]
                    or prior_groups[f"g-{index}"].get("status", "new") != "new" or not needs_context(report)):
                continue
            question = make_question(report, new_groups, matrix, mode)
            if question:
                group_candidates = [others for others in groups if others is not group]
                full_question = make_question(report, group_candidates, matrix, mode)
                if full_question:
                    groups.remove(group)
                    questions.append(question_card(report, full_question))
    serialized = [group for group in prior_groups.values() if group.get("status") in {"resolved", "declined"}]
    for group in groups:
        identifier = f"g-{group[0]['index']}"
        members = [row["index"] for row in group]
        earlier = prior_groups.get(identifier)
        serialized.append({**(earlier or {}), "id": identifier, "members": members,
                           "reviewed": bool(earlier and earlier["reviewed"] and earlier["members"] == members)})
    return {
        "reports": reports, "mode": mode, "departments": departments, "questions": questions,
        "groups": serialized,
    }


def question_card(report, question):
    return {**question, "id": f"q-{report['index']}", "report": report["index"], "decision": None}


def merge(report, groups, matrix, mode):
    candidates = [group for group in groups if all(
        context_pair(report, other) and semantic_pair(report, other, matrix, mode) for other in group)]
    if candidates:
        best = max(candidates, key=lambda group: mean(matrix[report["index"], row["index"]] for row in group))
        best.append(report)
    else:
        groups.append([report])


def route(state, kind):
    entry = TOPIC[kind]
    key = TARGET_CATEGORY.get(kind, kind)
    department = next((row for row in state["departments"] if
                       (entry[4] and row["id"].upper() == entry[4])
                       or row["category"].lower() in (kind, key, entry[1].lower())), None)
    if not department and kind != "other":
        department = next((row for row in state["departments"]
                           if re.search(entry[3], normalized(f"{row['name']} {row['scope']}"))), None)
    return (department["name"], department["action"] or entry[5]) if department else ("Ручная маршрутизация", entry[5])


def effective(report, question, value):
    field = question["field"]
    if field == "connectivity":
        if value == "Другие сайты не открывались":
            return {**report, "kinds": "network", "symptom": "", "theme": TOPIC["network"][1]}
        return report
    return {**report, field: value}


def draft(state, question, choice, other=""):
    report = state["reports"][question["report"]]
    selected = next((option for option in question["choices"] if option["value"] == choice), None)
    if selected:
        value, anchors = selected["value"], selected["anchors"]
    elif choice == "other" and question["field"] in {"building", "room"} and other.strip() and len(other.strip()) <= 120:
        value = building_name(other.strip()) if question["field"] == "building" else normalized(other.strip())
        anchors = [option["anchor"] for option in summarize_questions(state, question) if option["value"] == value]
    else:
        raise ValueError("Выберите вариант или введите уточнение.")
    updated = effective(report, question, value)
    matches = [group for group in state["groups"] if (group["members"][0] in anchors
               and group.get("status") not in {"resolved", "declined"})
               and all(context_pair(updated, view_report(state, i)) for i in group["members"])]
    target = matches[0] if len(matches) == 1 else None
    if target:
        group = describe_group(state, target)
        explanation = "Совпали место, близкое время и признаки сбоя."
        return {"value": value, "target": group["id"], "title": group["title"], "location": group["location"], "before": group["count"],
                "after": group["count"] + 1, "explanation": explanation}
    return {"value": value, "target": None, "title": TOPIC[updated["kinds"]][2], "before": 0, "after": 1,
            "explanation": "Сохраним обращение отдельным сигналом для проверки."}


def summarize_questions(state, question):
    return [{"value": option["value"], "anchor": anchor} for option in question["choices"] for anchor in option["anchors"]]


def view_report(state, index):
    report = state["reports"][index]
    for question in state["questions"]:
        if question["report"] == index and question["decision"]:
            report = effective(report, question, question["decision"]["value"])
            break
    building = building_name(report["building"])
    return report if building == report["building"] else {**report, "building": building}


def describe_group(state, group, sources=False):
    reports = [view_report(state, i) for i in group["members"]]
    anchor = reports[0]
    kind = anchor["kinds"]
    title = TOPIC[kind][2]
    if anchor["service"] and kind == "platform":
        title = f"{anchor['service']} · {('ошибка ' if anchor['symptom'].isdigit() else '') + anchor['symptom']}" if anchor["symptom"] else anchor["service"] + " · проблемы с доступом"
    location = place(anchor["building"], anchor["room"], "Место не указано")
    if kind == "platform" and len({report["building"] for report in reports}) > 1:
        location = "Несколько объектов"
    stamps = sorted(report["at"] for report in reports if report["at"])
    department, action = route(state, kind)
    return {
        "id": group["id"], "title": title, "location": location, "theme": anchor["theme"],
        "department": department, "action": action, "count": len(reports), "reviewed": group["reviewed"],
        "first": stamps[0] if stamps else None, "last": stamps[-1] if stamps else None,
        "ids": [report["id"] for report in reports],
        "criteria": (["Совпадают цифровой сервис и симптом", "Обращения поступили в близкое время"]
                     if kind == "platform" else ["Совпадают место и описанные признаки", "Обращения поступили в близкое время"])
                    if len(reports) > 1 else ["Найдено одно обращение по этой проблеме"],
        **({"sources": [public_report(report) for report in reports],
            "decisions": [{"id": question["id"], "source_id": state["reports"][question["report"]]["id"],
                           "value": question["decision"]["value"]} for question in state["questions"]
                          if question["decision"] and question["decision"]["group"] == group["id"]]} if sources else {}),
    }


def public_report(report):
    return {key: report[key] for key in ("id", "text", "raw_time", "at", "building", "room", "channel", "theme")}


def describe_question(state, question):
    options = summarize_questions(state, question)
    anchors = {option["anchor"] for option in options}
    candidates = [describe_group(state, group, sources=True) for group in state["groups"]
                  if group["members"][0] in anchors]
    why = {
        "building": "Для выбора группы нужно знать корпус.",
        "room": "Для выбора группы нужно знать аудиторию.",
        "connectivity": "Сервис мог быть недоступен из-за локального сбоя сети или собственной ошибки.",
    }[question["field"]]
    return {**question, "source": public_report(state["reports"][question["report"]]),
            "candidates": candidates, "why": why}
