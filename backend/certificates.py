from functools import lru_cache
from html import escape
from io import BytesIO
import os
from pathlib import Path
import re
from unicodedata import normalize


DEMO_STUDENTS = {
    "student-1": {"name": "Амина Примерова", "program": "Прикладная информатика",
                  "year": "2 курс", "form": "Очная"},
    "student-2": {"name": "Ислам Тестов", "program": "Менеджмент", "year": "3 курс", "form": "Очная"},
}
CERTIFICATE_STATUSES = {"new": "Запрошена", "review": "На проверке", "issued": "Готова", "declined": "Отклонена"}
CERTIFICATE_ACTIONS = {"new": ("review",), "review": ("issued", "declined"), "issued": (), "declined": ("review",)}
CERTIFICATE_TYPES = {"enrollment": "Справка об обучении",
                     "presentation": "Справка об обучении по месту требования"}
NAME_FIELDS = (("first_name", "Имя"), ("last_name", "Фамилия"), ("patronymic", "Отчество"))


def applicant_fields(first_name, last_name, patronymic, group):
    applicant = {}
    for (key, label), raw in zip(NAME_FIELDS, (first_name, last_name, patronymic)):
        value = normalize("NFC", raw.strip(" "))
        if not value and key == "patronymic":
            applicant[key] = ""
            continue
        if not re.fullmatch(r"[^\W\d_]+(?:[ ’'-][^\W\d_]+)*", value):
            raise ValueError(f"Проверьте поле «{label}». Допустимы буквы, пробел, дефис и апостроф.")
        applicant[key] = value
    name = normalize("NFC", group.strip(" "))
    if not re.fullmatch(r"\w[\w .()/–-]*", name) or not any(char.isalnum() for char in name):
        raise ValueError("Укажите название группы, например БИ-24-1.")
    applicant["group"] = name
    return applicant


def certificate_title(entry):
    return CERTIFICATE_TYPES.get(entry.get("certificate_type"), CERTIFICATE_TYPES["enrollment"])


def certificate_student(entry):
    if "applicant" not in entry:
        return DEMO_STUDENTS[entry["student"]]
    applicant = entry["applicant"]
    return {**applicant, "name": " ".join(applicant[key] for key in ("last_name", "first_name", "patronymic") if applicant[key])}


def certificate_view(entry, staff=False):
    fields = {"id": entry["id"], "title": certificate_title(entry), "status": entry["status"],
              "label": CERTIFICATE_STATUSES[entry["status"]], "created": entry["created"],
              "history": entry["history"]}
    if staff:
        fields |= {"student": certificate_student(entry), "actions": CERTIFICATE_ACTIONS[entry["status"]]}
    return fields


def advance_certificate(entry, status, timestamp, reason):
    if status not in CERTIFICATE_ACTIONS[entry["status"]]:
        raise ValueError("Этот переход недоступен для текущего статуса.")
    if status == "declined" and len(reason.strip()) < 4:
        raise ValueError("Укажите причину отказа.")
    entry["status"] = status
    entry["history"].append({"status": status, "at": timestamp,
                             **({"reason": reason.strip()} if status == "declined" else {})})
    if status == "issued":
        entry["issued"] = timestamp


@lru_cache
def register_fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    linux = Path("/usr/share/fonts/truetype/dejavu")
    assets = Path(os.environ["UNIPULSE_PDF_FONT_DIR"]) if "UNIPULSE_PDF_FONT_DIR" in os.environ else None
    choices = [(windows / "arial.ttf", windows / "arialbd.ttf"),
               (linux / "DejaVuSans.ttf", linux / "DejaVuSans-Bold.ttf")]
    if assets:
        choices.insert(0, (assets / "DejaVuSans.ttf", assets / "DejaVuSans-Bold.ttf"))
    pair = next((pair for pair in choices if all(path.is_file() for path in pair)), None)
    if not pair:
        raise RuntimeError("Не найдены шрифты для справки.")
    pdfmetrics.registerFont(TTFont("CertificateRegular", str(pair[0])))
    pdfmetrics.registerFont(TTFont("CertificateBold", str(pair[1])))


def make_certificate(entry):
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Paragraph

    register_fonts()
    student = certificate_student(entry)
    title = certificate_title(entry)
    output = BytesIO()
    page = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    page.setTitle("Демообразец справки об обучении")
    page.setAuthor("UniPulse")

    def line(label, x, y, size=13, bold=False, color="#163337"):
        page.setFont("CertificateBold" if bold else "CertificateRegular", size)
        page.setFillColor(color)
        page.drawString(x, y, label)

    def wrapped(value, style, x, top, available):
        paragraph = Paragraph(escape(value), style)
        _, used = paragraph.wrap(available, height)
        paragraph.drawOn(page, x, top - used)
        return used

    title_style = ParagraphStyle("CertificateTitle", fontName="CertificateBold", fontSize=25,
                                 leading=30, textColor="#163337")
    value_style = ParagraphStyle("CertificateValue", fontName="CertificateBold", fontSize=13,
                                 leading=17, textColor="#163337", splitLongWords=True)
    page.setFillColor("#102446")
    page.rect(0, height - 134, width, 134, fill=1, stroke=0)
    line("UniPulse", 58, height - 68, 26, True, "#E7F0FF")
    line("ДЕМООБРАЗЕЦ", 58, height - 104, 13, True, "#BFD6F6")
    top = height - 165
    top -= wrapped(title, title_style, 58, top, width - 116)
    if "applicant" in entry:
        line("Сведения из заявки студента", 58, top - 20, 12)
        rows = [(label, student[key] or "Не указано") for key, label in NAME_FIELDS]
        rows.append(("Название группы", student["group"]))
    else:
        line("Сведения из демонстрационного реестра студентов", 58, top - 20, 12)
        rows = [("Студент", student["name"]), ("Программа", student["program"]),
                ("Курс", student["year"]), ("Форма обучения", student["form"])]
    top -= 55
    for label, value in rows:
        line(label, 58, top - 13, 11, color="#4E6668")
        used = wrapped(value, value_style, 202, top, width - 260)
        top -= max(used + 10, 31)
        page.setStrokeColor("#D4E3DE")
        page.line(58, top, width - 58, top)
        top -= 13
    line("Запрос в UniPulse: " + entry["id"], 58, top - 22, 11)
    line("Дата выпуска образца: " + ".".join(reversed(entry["issued"][:10].split("-"))), 58, top - 46, 11)
    page.setFillColor("#E9EFF8")
    page.roundRect(58, 112, width - 116, 77, 9, fill=1, stroke=0)
    line("Не является официальным документом.", 73, 154, 13, True)
    line("Создано для демонстрации прототипа.", 73, 133, 11)
    page.showPage()
    page.save()
    return output.getvalue()
