"""Start the hosted demo with its own SQLite data directory."""

import os
from datetime import datetime, timedelta

import uvicorn

from .auth import staff_passwords
from .csv_io import load_appeals, load_departments
from .demo_history import prefill_demo_history
from .engine import analyze
from .main import DB, DEMO, LOCAL_TIME, database, persist, stored_workspace
from .semantics import availability
from secrets import token_urlsafe


def initialize_demo():
    staff_passwords()
    if availability() != "model":
        raise RuntimeError("Prepare MiniLM before starting the hosted demo.")
    with database(write=True) as connection:
        if stored_workspace(connection) is not None:
            return
        reference = datetime.now(LOCAL_TIME).replace(tzinfo=None, second=0, microsecond=0)
        records = load_appeals((DEMO / "appeals.csv").read_bytes())[0]
        newest = max(datetime.fromisoformat(row["at"]) for row in records)
        shift = reference - newest - timedelta(hours=3)
        for row in records:
            row["at"] = (datetime.fromisoformat(row["at"]) + shift).isoformat(timespec="minutes")
            row["raw_time"] = row["at"]
        departments = load_departments((DEMO / "departments.csv").read_bytes())
        state = analyze(records, departments)
        prefill_demo_history(state, records, reference)
        state["participation_salt"] = token_urlsafe(24)
        persist(connection, state)


if __name__ == "__main__":
    initialize_demo()
    print(f"UniPulse using {DB}", flush=True)
    uvicorn.run("backend.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
