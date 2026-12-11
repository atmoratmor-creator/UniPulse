import re

from .engine import CAMPUS_BUILDINGS, draft


def author_choices(question):
    values = [item["value"] for item in question["choices"]]
    if question["field"] == "building":
        values = [value for value in values if value in CAMPUS_BUILDINGS or re.fullmatch(r"Корпус \d{1,2}", value)]
    elif question["field"] == "room":
        values = [value for value in values if re.fullmatch(r"\d{1,4}(?:-\d{1,3})?[а-яa-z]?", value, re.I)]
    else:
        values = [value for value in values if value in {"Другие сайты открывались", "Другие сайты не открывались"}]
    return values


def author_question(question):
    if not question:
        return None
    response = question.get("author_response")
    return {
        "id": question["id"], "label": question["label"], "field": question["field"],
        "choices": author_choices(question), "custom": question["field"] in {"building", "room"},
        "answer": {key: response[key] for key in ("value", "at")} if response else None,
    }


def record_reply(state, question, choice, other, timestamp):
    if choice != "other" and choice not in author_choices(question):
        raise ValueError("Выберите вариант ответа из списка.")
    other = other.strip()
    if choice == "other":
        if not other or not all(char.isprintable() for char in other):
            raise ValueError("Введите уточнение в одну строку.")
    else:
        other = ""
    proposal = draft(state, question, choice, other)
    previous = question.get("author_response")
    if previous and previous["choice"] == choice and previous["other"] == other:
        return False
    question["author_response"] = {
        "choice": choice, "other": other, "value": proposal["value"], "at": timestamp,
        "revision": (previous["revision"] if previous else 0) + 1,
    }
    return True


def reply_revision(question):
    return question.get("author_response", {}).get("revision", 0)
