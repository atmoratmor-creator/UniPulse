import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .assistant import department_stats, guide_staff, guide_student
from .auth import ROLES, require_admin, require_staff, router as auth_router
from .certificates import CERTIFICATE_TYPES, advance_certificate, applicant_fields, certificate_view, make_certificate
from .clarifications import record_reply, reply_revision
from .csv_io import load_appeals, load_departments, parse_time
from .demo_history import VERSION as DEMO_HISTORY_VERSION, prefill_demo_history
from .engine import analyze, describe_question, draft
from .evaluation import evaluate
from .public import confirmable_case, pulse, similar_cases
from .workflow import (
    allowed, case_status, case_view, inbox_items, move, notification_targets, report_targets,
    resolution_round, response_for, sync_notifications, tracking_view,
)


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("UNIPULSE_DATA", ROOT / ".data"))
DB = DATA / "unipulse.sqlite3"
DEMO = ROOT / "backend" / "demo"
DIST = ROOT / "dist"
WORKSPACE = "workspace"
LOCAL_TIME = timezone(timedelta(hours=3))
app = FastAPI(title="UniPulse")
admin = APIRouter(dependencies=[Depends(require_admin)])


def now():
    return datetime.now(LOCAL_TIME).replace(tzinfo=None).isoformat(timespec="seconds")


@contextmanager
def database(write=False):
    DATA.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB, timeout=40)
    try:
        connection.execute("CREATE TABLE IF NOT EXISTS imports (id TEXT PRIMARY KEY, body TEXT NOT NULL)")
        connection.execute("""CREATE TABLE IF NOT EXISTS notifications (
            appeal TEXT PRIMARY KEY, role TEXT NOT NULL, created TEXT NOT NULL, is_read INTEGER NOT NULL DEFAULT 0
        )""")
        if write:
            connection.execute("BEGIN IMMEDIATE")
        with connection:
            yield connection
    finally:
        connection.close()


def stored_workspace(connection):
    row = connection.execute("SELECT body FROM imports WHERE id = ?", (WORKSPACE,)).fetchone()
    return json.loads(row[0]) if row else None


def persist(connection, state):
    connection.execute("INSERT OR REPLACE INTO imports (id, body) VALUES (?, ?)",
                       (WORKSPACE, json.dumps(state, ensure_ascii=False)))
    sync_notifications(connection, state)


def seed_paths():
    appeals, directory = (DATA / "input" / f"UniPulse_CHGU_{kind}_v2.csv" for kind in ("appeals", "departments"))
    return appeals, directory


def workspace_state(connection):
    state = stored_workspace(connection)
    if state and state.get("demo_history", {}).get("version") == DEMO_HISTORY_VERSION:
        if not state.get("participation_salt"):
            state["participation_salt"] = token_urlsafe(24)
            persist(connection, state)
        return state
    appeals, directory = seed_paths()
    records = load_appeals(appeals.read_bytes())[0] if appeals.is_file() and directory.is_file() else []
    if state is None:
        departments = load_departments((directory if records else DEMO / "departments.csv").read_bytes())
        if records:
            state = analyze(records, departments)
        else:
            state = {"reports": [], "groups": [], "questions": [], "mode": None, "departments": departments}
    prefill_demo_history(state, records, datetime.now(LOCAL_TIME).replace(tzinfo=None))
    state.setdefault("participation_salt", token_urlsafe(24))
    persist(connection, state)
    return state


def current_workspace():
    with database() as connection:
        state = stored_workspace(connection)
        if state and state.get("demo_history", {}).get("version") == DEMO_HISTORY_VERSION and state.get("participation_salt"):
            return state
    with database(write=True) as connection:
        return workspace_state(connection)


def find(items, item_id):
    item = next((item for item in items if item["id"] == item_id), None)
    if item is None:
        raise HTTPException(404, "Карточка не найдена.")
    return item


def accessible_group(state, item_id, role):
    group = find(state["groups"], item_id)
    if not allowed(state, group, role):
        raise HTTPException(404, "Карточка не найдена.")
    return group


def summary(state, role):
    groups = [case_view(state, group) for group in state["groups"] if allowed(state, group, role)]
    questions = []
    if role == "admin":
        for question in state["questions"]:
            if question["decision"]:
                continue
            report = state["reports"][question["report"]]
            questions.append({"id": question["id"], "label": question["label"], "source_id": report["id"],
                              "text": report["text"], "time": report["at"], "theme": report["theme"],
                              "answered_at": question.get("author_response", {}).get("at")})
    questions.sort(key=lambda item: (bool(item["answered_at"]), item["answered_at"] or item["time"] or ""), reverse=True)
    return {"id": WORKSPACE, "mode": state["mode"], "groups": sorted(groups, key=lambda item: (
        item["updated"] or item["last"] or ""), reverse=True), "questions": questions}


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/pulse")
def public_pulse(days: int = Query(7, ge=1, le=30), building: str = Query("", max_length=120)):
    return pulse(current_workspace(), datetime.now(LOCAL_TIME), days, building)


class IncomingAppeal(BaseModel):
    text: str = Field(max_length=3000)
    building: str = Field(default="", max_length=120)
    room: str = Field(default="", max_length=40)
    occurred: str = Field(default="", max_length=32)
    request_id: UUID | None = None


def draft_record(appeal):
    text = appeal.text.strip()
    if len(text) < 10:
        raise HTTPException(422, "Опишите проблему хотя бы десятью символами.")
    received_at = now()
    raw_time = appeal.occurred.strip() or received_at
    occurred, precise = parse_time(raw_time)
    if not occurred or not precise or occurred.startswith("1900"):
        raise HTTPException(422, "Укажите дату и время или оставьте поле пустым.")
    if datetime.fromisoformat(occurred) > datetime.fromisoformat(received_at) + timedelta(minutes=5):
        raise HTTPException(422, "Дата события не может быть в будущем.")
    return {"text": text, "at": occurred, "precise": True, "raw_time": raw_time,
            "received_at": received_at, "building": appeal.building.strip(), "room": appeal.room.strip()}


def identify_report(state, token, record, channel):
    identifier = "WEB-" + token.upper()[:12]
    if any(row["id"] == identifier for row in state["reports"]):
        identifier = "WEB-" + token.upper()
    return {**record, "id": identifier, "request_id": token,
            "tracking_code": token_urlsafe(24), "channel": channel}


def submission_receipt(state, report):
    return {"appeal": tracking_view(state, report, *report_targets(state)), "tracking_code": report["tracking_code"]}


@app.post("/api/appeals", status_code=201)
def submit_appeal(appeal: IncomingAppeal):
    draft = draft_record(appeal)
    token = (appeal.request_id or uuid4()).hex
    with database(write=True) as connection:
        state = workspace_state(connection)
        existing = next((row for row in state["reports"] if row.get("request_id") == token), None)
        if existing is None:
            record = identify_report(state, token, draft, "Веб-форма")
            state.update(analyze([record], state["departments"], state))
            existing = state["reports"][-1]
        if not existing.get("tracking_code"):
            existing["tracking_code"] = token_urlsafe(24)
        persist(connection, state)
        return submission_receipt(state, existing)


@app.post("/api/appeals/matches")
def appeal_matches(appeal: IncomingAppeal):
    return {"items": similar_cases(current_workspace(), draft_record(appeal))}


class ConfirmationRequest(BaseModel):
    reference: str = Field(min_length=36, max_length=36)
    request_id: UUID
    draft: IncomingAppeal | None = None


@app.post("/api/appeals/confirm", status_code=201)
def confirm_appeal(payload: ConfirmationRequest):
    with database(write=True) as connection:
        state = workspace_state(connection)
        token = payload.request_id.hex
        existing = next((row for row in state["reports"] if row.get("request_id") == token), None)
        if existing:
            if existing.get("confirmation") != payload.reference:
                raise HTTPException(409, "Это сообщение уже отправлено. Обновите карточку.")
            return submission_receipt(state, existing)
        for group in state["groups"]:
            candidate = confirmable_case(state, group)
            if candidate and candidate["reference"] == payload.reference:
                break
        else:
            raise HTTPException(409, "Карточка изменилась. При необходимости подайте новое обращение.")
        timestamp = now()
        if payload.draft:
            record = draft_record(payload.draft)
            if not any(item["reference"] == payload.reference for item in similar_cases(state, record)):
                raise HTTPException(409, "Совпадение изменилось. Проверьте похожие сбои заново.")
        else:
            record = {"text": f"Подтверждаю сбой: {candidate['title']}.", "raw_time": timestamp,
                      "at": timestamp[:16], "precise": True, "received_at": timestamp,
                      "building": candidate["building"], "room": candidate["room"]}
        anchor = candidate["anchor"]
        record = identify_report(state, token, record, "Подтверждение")
        record.update(index=len(state["reports"]), confirmation=payload.reference,
                      kinds=anchor["kinds"], theme=anchor["theme"], service=anchor["service"], symptom=anchor["symptom"],
                      explicit=False, historical=False, room_conflict=False, source_building=record["building"],
                      building_options=[candidate["building"]] if candidate["building"] else [])
        if anchor["kinds"] != "platform":
            record.update(building=candidate["building"], room=candidate["room"])
        state["reports"].append(record)
        group["members"].append(record["index"])
        persist(connection, state)
        return submission_receipt(state, record)


class TrackingRequest(BaseModel):
    codes: list[str] = Field(max_length=100)


@app.post("/api/my-appeals")
def my_appeals(payload: TrackingRequest):
    verified = {code for code in payload.codes if re.fullmatch(r"[A-Za-z0-9_-]{32}", code)}
    if not verified:
        return {"items": []}
    state = current_workspace()
    groups, questions = report_targets(state)
    items = [tracking_view(state, report, groups, questions) | {"tracking_code": report["tracking_code"]}
             for report in reversed(state["reports"]) if report.get("tracking_code") in verified]
    return {"items": items}


class FollowupRequest(BaseModel):
    tracking_code: str = Field(min_length=32, max_length=32)
    round: str = Field(max_length=80)
    answer: Literal["works", "still_broken"]


@app.post("/api/my-appeals/feedback")
def resolution_feedback(payload: FollowupRequest):
    with database(write=True) as connection:
        state = workspace_state(connection)
        report = next((row for row in state["reports"] if row.get("tracking_code") == payload.tracking_code), None)
        if report is None:
            raise HTTPException(404, "Обращение по этому коду не найдено.")
        targets = report_targets(state)
        group = targets[0].get(report["index"])
        if not group or resolution_round(group) != payload.round:
            raise HTTPException(409, "Статус карточки изменился. Проверьте её текущий этап.")
        previous = response_for(report, payload.round)
        if previous and previous["answer"] != payload.answer:
            raise HTTPException(409, "Ответ уже сохранён.")
        if not previous:
            report.setdefault("resolution_feedback", []).append(
                {"round": payload.round, "answer": payload.answer, "at": now()})
            persist(connection, state)
        return {"item": tracking_view(state, report, *targets) | {"tracking_code": report["tracking_code"]}}


class ClarificationReply(BaseModel):
    tracking_code: str = Field(min_length=32, max_length=32)
    question_id: str = Field(max_length=30)
    choice: str = Field(max_length=120)
    other: str = Field(default="", max_length=120)


@app.post("/api/my-appeals/clarification")
def answer_clarification(payload: ClarificationReply):
    with database(write=True) as connection:
        state = workspace_state(connection)
        report = next((row for row in state["reports"] if row.get("tracking_code") == payload.tracking_code), None)
        if report is None:
            raise HTTPException(404, "Обращение по этому коду не найдено.")
        groups, questions = report_targets(state)
        question = questions.get(report["index"])
        if not question or question["id"] != payload.question_id:
            raise HTTPException(409, "Вопрос уже рассмотрен или изменился. Обновите статус обращения.")
        try:
            changed = record_reply(state, question, payload.choice, payload.other, now())
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        if changed:
            persist(connection, state)
        return {"item": tracking_view(state, report, groups, questions) | {"tracking_code": report["tracking_code"]}}


class AssistantMessage(BaseModel):
    message: str = Field(min_length=2, max_length=1500)
    case_id: str | None = Field(default=None, max_length=80)


@app.post("/api/assistant")
def student_assistant(payload: AssistantMessage):
    return guide_student(current_workspace(), payload.message)


@app.post("/api/staff/assistant")
def staff_assistant(payload: AssistantMessage, role: str = Depends(require_staff)):
    state = current_workspace()
    group = accessible_group(state, payload.case_id, role) if payload.case_id else None
    return guide_staff(state, role, payload.message, group)


@app.get("/api/staff/statistics")
def staff_statistics(role: str = Depends(require_staff)):
    return department_stats(current_workspace(), role)


@admin.post("/api/staff/evaluation")
def run_evaluation():
    return evaluate(current_workspace()["departments"])


class Assignment(BaseModel):
    role: str = Field(max_length=40)
    reason: str = Field(min_length=3, max_length=400)


@admin.post("/api/staff/cases/{group_id}/assign")
def assign_case(group_id: str, answer: Assignment):
    if answer.role not in ROLES or len(answer.reason.strip()) < 3:
        raise HTTPException(422, "Выберите подразделение и укажите причину передачи.")
    with database(write=True) as connection:
        state = workspace_state(connection)
        group = find(state["groups"], group_id)
        current = case_view(state, group)["recipient"]
        if case_status(group) in {"resolved", "declined"}:
            raise HTTPException(409, "Сначала верните карточку в работу или на проверку.")
        if current != answer.role:
            group["assigned_role"] = answer.role
            group.setdefault("assignments", []).append({
                "from": ROLES[current], "to": ROLES[answer.role], "reason": answer.reason.strip(), "at": now(),
                "prior_reports": len(state["reports"]),
            })
            persist(connection, state)
        return {"group": case_view(state, group, sources=True), "batch": summary(state, "admin")}


def dean_access(role=Depends(require_staff)):
    if role not in {"admin", "dean"}:
        raise HTTPException(403, "Запросы справок доступны деканату и администратору.")
    return role


@app.get("/api/certificates/types")
def certificate_types():
    return {"types": [{"id": code, "name": name} for code, name in CERTIFICATE_TYPES.items()]}


class CertificateRequest(BaseModel):
    first_name: str = Field(max_length=50)
    last_name: str = Field(max_length=50)
    patronymic: str = Field(default="", max_length=50)
    group: str = Field(max_length=40)
    certificate_type: str = Field(max_length=40)
    request_id: UUID


@app.post("/api/certificates", status_code=201)
def request_certificate(payload: CertificateRequest):
    if payload.certificate_type not in CERTIFICATE_TYPES:
        raise HTTPException(422, "Выберите тип справки из списка.")
    try:
        applicant = applicant_fields(payload.first_name, payload.last_name, payload.patronymic, payload.group)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    with database(write=True) as connection:
        state = workspace_state(connection)
        requests = state.setdefault("certificates", [])
        token = payload.request_id.hex
        entry = next((row for row in requests if row["request_id"] == token), None)
        if entry is None:
            stamp = now()
            entry = {"id": "CERT-" + uuid4().hex[:10].upper(), "request_id": token, "tracking_code": token_urlsafe(24),
                     "applicant": applicant, "certificate_type": payload.certificate_type, "status": "new", "created": stamp,
                     "history": [{"status": "new", "at": stamp}]}
            requests.append(entry)
            persist(connection, state)
        elif entry.get("applicant") != applicant or entry.get("certificate_type") != payload.certificate_type:
            raise HTTPException(409, "Этот запрос уже отправлен с другими данными. Заполните новую заявку.")
        return {"item": certificate_view(entry), "tracking_code": entry["tracking_code"]}


class CertificateCode(BaseModel):
    code: str = Field(min_length=32, max_length=32)


def certificate_by_code(payload):
    state = current_workspace()
    entry = next((row for row in state.get("certificates", []) if row["tracking_code"] == payload.code), None)
    if entry is None:
        raise HTTPException(404, "Запрос справки по этому коду не найден.")
    return entry


@app.post("/api/certificates/track")
def track_certificate(payload: CertificateCode):
    return {"item": certificate_view(certificate_by_code(payload))}


def certificate_document(entry):
    if entry["status"] != "issued":
        raise HTTPException(409, "Деканат пока не выпустил справку.")
    return Response(make_certificate(entry), media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="unipulse-{entry["id"]}-demo.pdf"',
        "Cache-Control": "no-store",
    })


@app.post("/api/certificates/document")
def download_certificate(payload: CertificateCode):
    return certificate_document(certificate_by_code(payload))


@app.get("/api/staff/certificates")
def list_certificates(role=Depends(dean_access)):
    rows = reversed(current_workspace().get("certificates", []))
    return {"items": [certificate_view(entry, staff=True) for entry in rows]}


class CertificateChange(BaseModel):
    status: str = Field(max_length=20)
    reason: str = Field(default="", max_length=500)


@app.post("/api/staff/certificates/{certificate_id}/status")
def change_certificate(certificate_id: str, payload: CertificateChange, role=Depends(dean_access)):
    with database(write=True) as connection:
        state = workspace_state(connection)
        entry = find(state.get("certificates", []), certificate_id)
        try:
            advance_certificate(entry, payload.status, now(), payload.reason)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        if payload.status == "issued":
            make_certificate(entry)
        persist(connection, state)
        return {"item": certificate_view(entry, staff=True)}


@app.get("/api/staff/certificates/{certificate_id}/document")
def staff_certificate_document(certificate_id: str, role=Depends(dean_access)):
    return certificate_document(find(current_workspace().get("certificates", []), certificate_id))


@app.get("/api/staff/cases")
def cases(role: str = Depends(require_staff)):
    return summary(current_workspace(), role)


@app.get("/api/staff/cases/{group_id}")
def get_case(group_id: str, role: str = Depends(require_staff)):
    state = current_workspace()
    return case_view(state, accessible_group(state, group_id, role), sources=True)


class StatusChange(BaseModel):
    status: str
    note: str = Field(default="", max_length=500)
    reason: str = Field(default="", max_length=32)


@app.post("/api/staff/cases/{group_id}/status")
def change_status(group_id: str, answer: StatusChange, role: str = Depends(require_staff)):
    with database(write=True) as connection:
        state = workspace_state(connection)
        group = accessible_group(state, group_id, role)
        try:
            move(group, answer.status, now(), role, answer.note.strip(), answer.reason)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        persist(connection, state)
        return {"group": case_view(state, group, sources=True), "batch": summary(state, role)}


@app.get("/api/staff/inbox")
def get_inbox(role: str = Depends(require_staff)):
    current_workspace()
    with database() as connection:
        return {"items": inbox_items(connection, stored_workspace(connection), role)}


@app.post("/api/staff/inbox/{appeal_id}/read")
def read_notification(appeal_id: str, role: str = Depends(require_staff)):
    with database(write=True) as connection:
        item = notification_targets(workspace_state(connection)).get(appeal_id)
        if not item or (item["role"] != role and role != "admin"):
            raise HTTPException(404, "Уведомление не найдено.")
        if item["role"] == role:
            connection.execute("UPDATE notifications SET is_read = 1 WHERE appeal = ?", (appeal_id,))
    return {"ok": True}


@admin.get("/api/staff/questions/{question_id}")
def get_question(question_id: str):
    state = current_workspace()
    return staff_question(state, find(state["questions"], question_id))


def staff_question(state, question):
    result = describe_question(state, question)
    result["revision"] = reply_revision(question)
    response = question.get("author_response")
    if response and not question["decision"]:
        try:
            result["author_proposal"] = draft(state, question, response["choice"], response["other"])
        except ValueError:
            result["author_proposal"] = None
    return result


class Answer(BaseModel):
    choice: str = Field(max_length=120)
    other: str = Field(default="", max_length=120)
    revision: int = Field(default=0, ge=0)


class Decision(Answer):
    target: str | None = None


def checked_draft(state, question, answer):
    if question["decision"]:
        raise HTTPException(409, "Уточнение уже учтено.")
    if answer.revision != reply_revision(question):
        raise HTTPException(409, "Автор изменил ответ. Откройте карточку заново, чтобы увидеть уточнение.")
    try:
        return draft(state, question, answer.choice, answer.other)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@admin.post("/api/staff/questions/{question_id}/preview")
def preview_decision(question_id: str, answer: Answer):
    state = current_workspace()
    return checked_draft(state, find(state["questions"], question_id), answer)


@admin.post("/api/staff/questions/{question_id}/confirm")
def confirm_decision(question_id: str, answer: Decision):
    with database(write=True) as connection:
        state = workspace_state(connection)
        question = find(state["questions"], question_id)
        proposed = checked_draft(state, question, answer)
        if answer.target != proposed["target"]:
            raise HTTPException(409, "Состав групп изменился. Проверьте новое предложение.")
        if proposed["target"]:
            group = find(state["groups"], proposed["target"])
            group["members"].append(question["report"])
            group["reviewed"] = False
        else:
            group = {"id": f"g-{question['report']}", "members": [question["report"]], "reviewed": False}
            state["groups"].append(group)
        question["decision"] = {"group": group["id"], "value": proposed["value"]}
        if case_status(group) == "new":
            move(group, "review", now(), "admin")
        persist(connection, state)
        return {"group": case_view(state, group, sources=True), "batch": summary(state, "admin")}


@admin.post("/api/staff/questions/{question_id}/undo")
def undo_decision(question_id: str):
    with database(write=True) as connection:
        state = workspace_state(connection)
        question = find(state["questions"], question_id)
        if question["decision"]:
            group = find(state["groups"], question["decision"]["group"])
            if case_status(group) in {"resolved", "declined"}:
                raise HTTPException(409, "Чтобы исправить связь, верните карточку в работу.")
            removed_anchor = group["members"][0] == question["report"]
            group["members"].remove(question["report"])
            group["reviewed"] = False
            if not group["members"]:
                state["groups"].remove(group)
            elif removed_anchor:
                previous_id = group["id"]
                group["id"] = f"g-{group['members'][0]}"
                for other in state["questions"]:
                    if other["decision"] and other["decision"]["group"] == previous_id:
                        other["decision"]["group"] = group["id"]
            question["decision"] = None
            persist(connection, state)
        return {"question": staff_question(state, question), "batch": summary(state, "admin")}


app.include_router(auth_router)
app.include_router(admin)

if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/", include_in_schema=False)
@app.get("/admin", include_in_schema=False)
@app.get("/admin/", include_in_schema=False)
def application():
    if (DIST / "index.html").is_file():
        return FileResponse(DIST / "index.html")
    return Response("UniPulse API. Build the frontend with pnpm build or start pnpm dev.", media_type="text/plain")
