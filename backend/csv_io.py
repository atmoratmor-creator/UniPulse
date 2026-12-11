import csv
import io
import re
from datetime import datetime, timedelta, timezone


ALIASES = {
    "id": ("id", "appeal_id", "номер", "идентификатор", "номер обращения"),
    "date": ("date", "дата"),
    "time": ("datetime", "created_at", "timestamp", "time", "дата и время", "время"),
    "text": ("text", "message", "текст", "обращение", "текст обращения"),
    "building": ("building", "корпус", "здание", "объект"),
    "room": ("room", "аудитория", "кабинет", "помещение"),
    "channel": ("channel", "канал"),
}
MAX_ROWS = 2000


def parse_csv(content):
    try:
        raw = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw = content.decode("cp1251", errors="replace")
    line = next((line for line in raw.splitlines() if line.strip()), "")
    try:
        dialect = csv.Sniffer().sniff(line, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(raw.strip("\r\n")), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("Файл пуст. Нужны заголовки столбцов и хотя бы одна строка.")
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("В CSV есть одинаковые заголовки. Назовите столбцы по-разному.")
    return reader.fieldnames, reader


def get_columns(fields, aliases):
    names = {field.strip().casefold(): field for field in fields}
    return {key: next((names[name] for name in options if name in names), None)
            for key, options in aliases.items()}


def parse_time(value):
    value = value.strip()
    if not value:
        return None, False
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        for fmt in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%d.%m.%Y"):
            try:
                stamp = datetime.strptime(value, fmt)
                break
            except ValueError:
                continue
        else:
            for fmt in ("%H:%M:%S", "%H:%M"):
                try:
                    return datetime.strptime(value, fmt).isoformat(timespec="minutes"), True
                except ValueError:
                    continue
            return None, False
    if stamp.tzinfo:
        stamp = stamp.astimezone(timezone(timedelta(hours=3))).replace(tzinfo=None)
    dated = bool(re.search(r"[T ]\d{1,2}:\d{2}", value))
    return stamp.isoformat(timespec="minutes") if dated else stamp.date().isoformat(), dated


def load_appeals(content, text_column=None):
    fields, reader = parse_csv(content)
    columns = get_columns(fields, ALIASES)
    if text_column in fields:
        columns["text"] = text_column
    if not columns["text"]:
        return [], {"fields": fields, "needs_text": True, "sample": [], "warnings": []}
    items, seen = [], set()
    blank = duplicates = invalid = 0
    for number, row in enumerate(reader, 2):
        if number > MAX_ROWS + 1:
            raise ValueError(f"За один раз можно обработать до {MAX_ROWS} обращений.")
        cell = lambda key: (row.get(columns[key]) or "").strip()
        if not cell("text"):
            blank += 1
            continue
        identifier = cell("id") or f"строка-{number}"
        if identifier in seen:
            duplicates += 1
            continue
        seen.add(identifier)
        raw_time = cell("time")
        if cell("date") and re.fullmatch(r"\d{1,2}:\d{2}(?::\d{2})?", raw_time):
            raw_time = f"{cell('date')} {raw_time}"
        raw_time = raw_time or cell("date")
        stamp, precise = parse_time(raw_time)
        invalid += bool(raw_time and not stamp)
        items.append({
            "id": identifier, "text": cell("text"), "raw_time": raw_time,
            "at": stamp, "precise": precise, "building": cell("building"),
            "room": cell("room"), "channel": cell("channel"),
        })
    if not items:
        raise ValueError("В выбранном столбце нет текста обращений.")
    warnings = []
    if blank:
        warnings.append(f"Пропущено строк без текста: {blank}.")
    if duplicates:
        warnings.append(f"Пропущено повторных ID: {duplicates}.")
    if invalid:
        warnings.append(f"Не удалось прочитать дату у {invalid} обращений.")
    return items, {
        "sample": items[:5], "fields": fields, "needs_text": False, "warnings": warnings,
        "total": len(items), "missing_building": sum(not item["building"] for item in items),
        "missing_room": sum(not item["room"] for item in items),
    }


def load_departments(content):
    fields, reader = parse_csv(content)
    columns = get_columns(fields, {
        "id": ("department_id", "id", "код"),
        "name": ("department_name", "department", "name", "подразделение", "название"),
        "category": ("category", "категория", "тема"),
        "scope": ("responsibilities", "scope", "зона ответственности", "обязанности"),
        "action": ("action", "recommendation", "действие", "рекомендация"),
    })
    if not columns["name"]:
        raise ValueError("В справочнике нужен столбец с названием подразделения.")
    result = []
    for row in reader:
        values = {key: (row.get(field) or "").strip() for key, field in columns.items()}
        if values["name"]:
            result.append(values)
    if not result:
        raise ValueError("В справочнике нет подразделений.")
    return result


