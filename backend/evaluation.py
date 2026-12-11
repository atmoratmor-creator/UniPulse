from itertools import combinations
from time import perf_counter

from .auth import ROLES
from .engine import TOPIC, analyze
from .workflow import group_role


# ID, date/time, building, room, report, expected topic, event, queue, clarification.
# These labels are used only for evaluation. The analyzer receives the first five columns.
CASES = (
    ("B01", "10T08:30", "1", "305", "В первом корпусе в 305-й с начала занятия пропал интернет.", "network", "network-a", "it", None),
    ("B02", "10T08:37", "1", "305", "Ноутбуки в кабинете 305 не подключаются к сети, остались без материалов.", "network", "network-a", "it", None),
    ("B03", "10T08:43", "1", "305", "В той же аудитории 305 точка Wi-Fi перестала отвечать.", "network", "network-a", "it", None),
    ("B04", "10T08:34", "2", "305", "Во втором корпусе в 305-й аудитории пропал интернет.", "network", "network-b", "it", None),
    ("B05", "10T08:42", "2", "305", "В 305-м кабинете второго корпуса сеть недоступна с начала пары.", "network", "network-b", "it", None),
    ("B06", "10T08:39", "", "305", "В аудитории 305 снова нет Wi-Fi.", "network", None, "admin", "building"),
    ("B07", "09T08:30", "1", "305", "К первой паре в первом корпусе не работала сеть в 305.", "network", "network-prior", "it", None),
    ("B08", "10T08:46", "1", "305", "Интернет уже восстановили, теперь страницы открываются.", "network", "recovery", "it", None),
    ("B09", "10T08:38", "1", "305", "В аудитории 305 первого корпуса не открывается UComplex. С другими сайтами не пробовали.", "platform", None, "admin", "connectivity"),
    ("B10", "10T09:25", "2", "412", "В аудитории 412 не включается проектор.", "projector", "projection", "it", None),
    ("B11", "10T09:29", "2", "412", "Подключили ноутбук к проектору, а на экране ничего не видно.", "projector", "projection", "it", None),
    ("B12", "10T09:33", "2", "412", "Мой монитор в компьютерном классе 412 чёрный, компьютер не включается.", "computer", "desktop", "it", None),
    ("B13", "10T09:31", "2", "413", "На занятии в соседней аудитории 413 перестал работать проектор.", "projector", "projection-next", "it", None),
    ("B14", "10T09:35", "2", "", "Проектор перестал показывать презентацию во втором корпусе.", "projector", None, "admin", "room"),
    ("B15", "10T10:15", "1", "201", "В UComplex после входа выдаёт ошибку 503.", "platform", "u503", "it", None),
    ("B16", "10T10:25", "3", "112", "Не получается открыть UComplex, на странице ошибка 503.", "platform", "u503", "it", None),
    ("B17", "10T10:31", "", "", "При входе в UComplex снова ошибка 503, с телефона тоже.", "platform", "u503", "it", None),
    ("B18", "10T10:33", "1", "201", "При входе в UComplex появляется ошибка 401.", "platform", "u401", "it", None),
    ("B19", "10T10:20", "2", "221", "В e-Complex не могу зайти, а мне срочно нужна справка.", "platform", "u-login", "it", None),
    ("B20", "10T11:01", "1", "210", "В аудитории холодно, батареи остыли.", "climate", "heat", "operations", None),
    ("B21", "10T11:10", "1", "210", "В 210-й сидим в куртках, отопление не греет.", "climate", "heat", "operations", None),
    ("B22", "10T11:20", "1", "210", "Из крана у 210-й идёт вода, на полу лужа.", "leak", "water", "operations", None),
    ("B23", "10T11:26", "1", "210", "В розетке возле двери аудитории 210 нет питания.", "power", "power", "operations", None),
    ("B24", "10T12:01", "", "", "Подскажите, как заказать справку об обучении через UComplex?", "documents", "document", "dean", None),
    ("B25", "10T12:03", "", "", "Не пришла стипендия за ноябрь, прошу уточнить перечисление.", "payment", "scholarship", "finance", None),
    ("B26", "10T12:06", "", "", "Одногруппника травят, куда можно обратиться за поддержкой?", "social", "social", "social", None),
    ("B27", "10T12:08", "", "", "Предлагаю поставить велопарковку возле входа.", "ideas", "idea", "social", None),
    ("B28", "10T12:09", "", "", "У группы поменялось расписание занятий, где узнать новый кабинет?", "schedule", "schedule", "academic", None),
    ("B29", "10T12:11", "", "", "У библиотеки задержался возврат учебника, как вернуть книгу?", "library", "library", "academic", None),
    ("B30", "10T12:13", "", "", "На сайте не нашла, где зарегистрироваться на научную конференцию.", "science", "science", "academic", None),
    ("B31", "10T12:16", "Столовая, б-р Дудаева, 17", "", "У кассы столовой не работает терминал оплаты.", "dining", "dining", "operations", None),
    ("B32", "10T12:18", "", "", "Добрый день. Не понимаю, у кого это можно уточнить.", "other", "unclear", "admin", None),
    ("B33", "10T13:30", "3", "114", "Wi-Fi пропадает каждый раз, когда начинается пара в 114-й третьего корпуса.", "network", "network-c", "it", None),
    ("B34", "10T13:37", "3", "114", "Все устройства потеряли подключение, страницы перестали загружаться прямо во время занятия.", "network", "network-c", "it", None),
)


def pairs(groups):
    return {tuple(sorted((left, right))) for group in groups for left, right in combinations(group, 2)}


def evaluate(departments):
    inputs, gold = [], {}
    for identifier, moment, building, room, text, kind, event, role, question in CASES:
        stamp = "2026-12-" + moment
        inputs.append({"id": identifier, "text": text, "building": building, "room": room, "at": stamp,
                       "raw_time": stamp, "precise": True, "channel": "Контрольный набор"})
        gold[identifier] = (kind, event, role, question)
    start = perf_counter()
    state = analyze(inputs, departments)
    milliseconds = round(1000 * (perf_counter() - start))
    assignments = {index: group_role(state, group) for group in state["groups"] for index in group["members"]}
    asked = {item["report"]: item["field"] for item in state["questions"]}
    expected_groups = {}
    for identifier, (_, event, _, _) in gold.items():
        if event:
            expected_groups.setdefault(event, []).append(identifier)
    expected = pairs(expected_groups.values())
    actual = pairs([state["reports"][index]["id"] for index in group["members"]] for group in state["groups"])
    matches = actual & expected
    rows = []
    for index, report in enumerate(state["reports"]):
        kind, _, role, question = gold[report["id"]]
        routed = assignments.get(index, "admin")
        found_question = asked.get(index)
        rows.append({
            "id": report["id"], "text": report["text"], "building": report["building"], "room": report["room"],
            "expected_topic": TOPIC[kind][2], "topic": TOPIC[report["kinds"]][2], "topic_ok": kind == report["kinds"],
            "expected_role": ROLES[role], "role": ROLES[routed], "route_ok": role == routed,
            "expected_question": question, "question": found_question, "question_ok": question == found_question,
        })
    return {
        "total": len(rows), "mode": state["mode"], "milliseconds": milliseconds,
        "topics_ok": sum(row["topic_ok"] for row in rows), "routes_ok": sum(row["route_ok"] for row in rows),
        "questions_expected": sum(item[3] is not None for item in gold.values()),
        "questions_ok": sum(row["expected_question"] is not None and row["question_ok"] for row in rows),
        "questions_unneeded": sum(row["expected_question"] is None and row["question"] is not None for row in rows),
        "links_correct": len(matches), "links_suggested": len(actual), "links_expected": len(expected),
        "wrong_links": sorted(actual - expected), "missed_links": sorted(expected - actual), "rows": rows,
    }
