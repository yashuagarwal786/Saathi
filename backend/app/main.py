from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles

from .engine import evaluate_scheme, next_question

ROOT = Path(__file__).parent
DB_PATH = Path(os.environ.get("SAATHI_DB", ROOT.parent / "saathi.sqlite3"))
SCHEMES: list[dict[str, Any]] = json.loads((ROOT / "schemes.json").read_text(encoding="utf-8"))

app = FastAPI(title="Scheme Saathi API", version="1.0.0", description="A deterministic, source-linked benefit discovery MVP. This service does not grant or submit benefits.")
app.add_middleware(CORSMiddleware, allow_origins=[origin for origin in os.environ.get("SAATHI_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if origin], allow_methods=["GET", "POST", "DELETE", "OPTIONS"], allow_headers=["*"])


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def audit(conn: sqlite3.Connection, session_id: str, agent: str, tool: str, payload: dict[str, Any], summary: str) -> None:
    prior = conn.execute("SELECT hash FROM audit WHERE session_id=? ORDER BY seq DESC LIMIT 1", (session_id,)).fetchone()
    prev = prior["hash"] if prior else "0" * 64
    entry = {"ts": now(), "session_id": session_id, "agent": agent, "tool": tool,
             "input_hash": hashlib.sha256(canonical(payload).encode()).hexdigest(),
             "output_summary": summary, "prev_hash": prev}
    digest = hashlib.sha256((prev + canonical(entry)).encode()).hexdigest()
    conn.execute("INSERT INTO audit(session_id, ts, agent, tool, input_hash, output_summary, prev_hash, hash) VALUES(?,?,?,?,?,?,?,?)",
                 (session_id, entry["ts"], agent, tool, entry["input_hash"], summary, prev, digest))


@app.on_event("startup")
def startup() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, language TEXT NOT NULL DEFAULT 'en', created_at TEXT NOT NULL, consents TEXT NOT NULL DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS profiles(session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, facts TEXT NOT NULL DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, role TEXT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, ts TEXT NOT NULL, agent TEXT NOT NULL, tool TEXT NOT NULL, input_hash TEXT NOT NULL, output_summary TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reminders(id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, text TEXT NOT NULL, when_at TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0);
        """)


class NewSession(BaseModel):
    language: str = "en"


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    language: str | None = None


class ConsentIn(BaseModel):
    action: str
    granted: bool


class ReminderIn(BaseModel):
    text: str = Field(min_length=1, max_length=240)
    when: str = Field(min_length=1, max_length=80)


class ProfileIn(BaseModel):
    field: str
    value: Any


def load_session(conn: sqlite3.Connection, session_id: str) -> tuple[sqlite3.Row, dict[str, Any]]:
    session = conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
    if not session:
        raise HTTPException(404, "Session not found")
    row = conn.execute("SELECT facts FROM profiles WHERE session_id=?", (session_id,)).fetchone()
    return session, json.loads(row["facts"] if row else "{}")


def extract_explicit_facts(text: str, facts: dict[str, Any], previous_question: str = "") -> dict[str, Any]:
    """Small, quote-backed demo extractor; never infers income, caste or eligibility."""
    t = text.casefold()
    updates: dict[str, Any] = {}
    quote = text[:240]
    if any(word in t for word in ("rajasthan", "राजस्थान")):
        updates["location_state"] = "Rajasthan"
    elif any(word in t for word in ("gujarat", "गुजरात")):
        updates["location_state"] = "Gujarat"
    elif any(word in t for word in ("bihar", "बिहार")):
        updates["location_state"] = "Bihar"
    if any(word in t for word in ("village", "rural", "गाँव", "गांव", "ग्रामीण")):
        updates["area_type"] = "rural"
    elif "urban" in t or "शहर" in t:
        updates["area_type"] = "urban"
    if any(word in t for word in ("farmer", "farming", "farm", "किसान", "खेती")):
        updates["intent"] = "agriculture"
    if any(word in t for word in ("health", "hospital", "medical", "स्वास्थ्य", "अस्पताल")):
        updates["intents"] = list(set(facts.get("intents", []) + ["health"]))
    if any(word in t for word in ("school", "daughter", "girl child", "बेटी", "स्कूल")):
        updates["intents"] = list(set(facts.get("intents", []) + ["education"]))
    if any(word in t for word in ("pension", "widow", "विधवा", "पेंशन")):
        updates["intents"] = list(set(facts.get("intents", []) + ["social_security"]))
    if re.search(r"\b(?:have|has|own|owns)\s+(?:a\s+|any\s+)?(?:piece of\s+)?land\b", t) or "जमीन है" in t:
        updates["has_land"] = True
    if any(phrase in t for phrase in ("no land", "do not own land", "don't own land", "जमीन नहीं")):
        updates["has_land"] = False
    ages = re.search(r"\b(?:my (?:daughter|girl|child) is|girl child is|daughter is|child is)\s+(\d{1,2})\b", t)
    if not ages:
        ages = re.search(r"\b(?:girl|daughter|child)\s+(?:aged|age)\s*(\d{1,2})\b", t)
    if ages:
        updates["girl_child_age"] = int(ages.group(1))
        updates["child_under_10"] = int(ages.group(1)) < 10
    if any(phrase in t for phrase in ("job card", "job-card", "जॉब कार्ड")):
        updates["job_card"] = not any(phrase in t for phrase in ("no job card", "don't have job card", "do not have job card", "जॉब कार्ड नहीं"))
    yes = bool(re.fullmatch(r"\s*(?:yes|yeah|yep|correct|true|हाँ|हां|जी|सही)\s*[.!]?\s*", t))
    no = bool(re.fullmatch(r"\s*(?:no|nope|not|false|नहीं|ना|जी नहीं)\s*[.!]?\s*", t))
    if yes or no:
        prior = previous_question.casefold()
        contextual = None
        if "own cultivable agricultural land" in prior or "खेती की ज़मीन" in prior:
            contextual = "has_land"
        elif "owned by an institution" in prior or "किसी संस्था" in prior:
            contextual = "institutional_landholder"
        elif "exclusion category" in prior or "अपवर्जन श्रेणी" in prior:
            contextual = "pmkisan_exclusion"
        elif "beneficiary list" in prior or "लाभार्थी सूची" in prior:
            contextual = "scheme_registry_match"
        elif "unskilled manual work" in prior or "अकुशल काम" in prior:
            contextual = "unskilled_work_willing"
        elif "reached her 10th birthday" in prior or "10वाँ जन्मदिन" in prior:
            contextual = "child_under_10"
        elif "job card" in prior or "जॉब कार्ड" in prior:
            contextual = "job_card"
        if contextual:
            updates[contextual] = (not yes) if contextual == "child_under_10" else yes
    for key, value in updates.items():
        if key in ("intent", "intents"):
            facts[key] = value
        else:
            facts[key] = {"value": value, "source": "user_said", "quote": quote, "turn_id": None}
    if "woman" in t or "i am a woman" in t or "मैं महिला" in t:
        facts["is_woman"] = {"value": True, "source": "user_said", "quote": quote, "turn_id": None}
    return facts


def plain(profile: dict[str, Any]) -> dict[str, Any]:
    return {key: (value.get("value") if isinstance(value, dict) and "value" in value else value) for key, value in profile.items()}


def get_results(profile: dict[str, Any]) -> list[dict[str, Any]]:
    facts = plain(profile)
    return [evaluate_scheme(scheme, facts) for scheme in SCHEMES]


def recommended(results: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    t = query.casefold()
    if any(k in t for k in ("farm", "farmer", "kisan", "land", "agriculture", "किसान", "खेती")):
        ids = {"pm-kisan", "mgnrega"}
    elif any(k in t for k in ("health", "hospital", "medical", "स्वास्थ्य", "अस्पताल")):
        ids = {"pm-jay"}
    elif any(k in t for k in ("school", "education", "daughter", "girl", "child", "बेटी", "स्कूल")):
        ids = {"sukanya", "palanhar"}
    elif any(k in t for k in ("pension", "widow", "age", "पेंशन", "विधवा")):
        ids = {"nsap"}
    elif any(k in t for k in ("pregnan", "matern", "birth", "मातृत्व", "गर्भ")):
        ids = {"pmmvy"}
    else:
        ids = {"pm-kisan", "pm-jay", "awas", "nsap"}
    return [r for r in results if r["scheme_id"] in ids]


def public_scheme(item: dict[str, Any], language: str = "en") -> dict[str, Any]:
    return {**item, "name": item["name"].get(language, item["name"]["en"]), "benefit_summary": item["benefit_summary"].get(language, item["benefit_summary"]["en"]), "citations": [{**c, "verified_quote": c.get("quote_verified", False)} for c in item["citations"]]}


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "scheme-saathi", "eligibility": "deterministic"}


@app.delete("/api/session/{session_id}")
def delete_session(session_id: str) -> Response:
    with connect() as conn:
        load_session(conn, session_id)
        conn.execute("DELETE FROM sessions WHERE id=?", (session_id,))
    return Response(status_code=204)


@app.get("/api/schemes")
def list_schemes(language: str = "en") -> dict[str, Any]:
    return {"schemes": [public_scheme(s, language) for s in SCHEMES], "count": len(SCHEMES), "data_status": "seeded official source links; source freshness varies and must be checked on the linked portal"}


@app.post("/api/session")
def create_session(data: NewSession) -> dict[str, str]:
    session_id = str(uuid.uuid4())
    lang = "hi" if data.language.casefold().startswith("hi") else "en"
    with connect() as conn:
        conn.execute("INSERT INTO sessions(id, language, created_at) VALUES(?,?,?)", (session_id, lang, now()))
        conn.execute("INSERT INTO profiles(session_id, facts) VALUES(?, '{}')", (session_id,))
        audit(conn, session_id, "intake", "create_session", {}, "New private discovery session created.")
    return {"session_id": session_id, "language": lang}


@app.get("/api/session/{session_id}/state")
def state(session_id: str) -> dict[str, Any]:
    with connect() as conn:
        session, profile = load_session(conn, session_id)
        messages = [dict(m) for m in conn.execute("SELECT role, text, created_at FROM messages WHERE session_id=? ORDER BY id", (session_id,))]
        consents = json.loads(session["consents"])
    results = get_results(profile)
    return {"session_id": session_id, "language": session["language"], "profile": profile, "results": results, "messages": messages, "consents": consents, "decision_notice": "Decision support only. Final eligibility is determined by the scheme authority."}


@app.post("/api/session/{session_id}/profile")
def update_profile(session_id: str, data: ProfileIn) -> dict[str, Any]:
    allowed = {"has_land", "institutional_landholder", "pmkisan_exclusion", "child_under_10", "girl_child_age", "location_state", "area_type", "scheme_registry_match", "unskilled_work_willing", "job_card", "is_woman", "pregnancy_count", "has_bank_account"}
    if data.field not in allowed:
        raise HTTPException(400, "This field cannot be set by the prototype.")
    if not data.field.endswith("_age") and data.field not in {"location_state", "area_type", "pregnancy_count"} and not isinstance(data.value, bool):
        raise HTTPException(422, "Expected a yes/no answer for this field.")
    with connect() as conn:
        session, profile = load_session(conn, session_id)
        if not json.loads(session["consents"]).get("save_profile", False):
            raise HTTPException(403, detail={"code": "CONSENT_REQUIRED", "action": "save_profile", "message": "Ask for and record consent before saving profile changes."})
        profile[data.field] = {"value": data.value, "source": "user_said", "quote": f"User explicitly answered {data.field}.", "turn_id": None}
        conn.execute("UPDATE profiles SET facts=? WHERE session_id=?", (canonical(profile), session_id))
        audit(conn, session_id, "intake", "record_explicit_answer", {"field": data.field, "value": data.value}, f"Recorded an explicit answer for {data.field}.")
    return {"profile": profile, "results": get_results(profile)}


@app.post("/api/session/{session_id}/message")
def send_message(session_id: str, data: MessageIn) -> dict[str, Any]:
    text = data.text.strip()
    if not text:
        raise HTTPException(422, "Please enter a message.")
    detected_language = "hi" if re.search(r"[\u0900-\u097f]", text) else "en"
    language = data.language.casefold() if data.language and data.language.casefold() in {"en", "hi"} else detected_language
    with connect() as conn:
        session, saved_profile = load_session(conn, session_id)
        conn.execute("UPDATE sessions SET language=? WHERE id=?", (language, session_id))
        turn = conn.execute("INSERT INTO messages(session_id, role, text, created_at) VALUES(?,?,?,?)", (session_id, "user", text, now())).lastrowid
        history = conn.execute("SELECT role, text FROM messages WHERE session_id=? ORDER BY id", (session_id,)).fetchall()
        profile = dict(saved_profile)
        previous_question = ""
        for message in history:
            if message["role"] == "assistant":
                previous_question = message["text"]
                continue
            profile = extract_explicit_facts(message["text"], profile, previous_question)
            previous_question = ""
        for value in profile.values():
            if isinstance(value, dict) and value.get("turn_id") is None:
                value["turn_id"] = turn
        consents = json.loads(session["consents"])
        if consents.get("save_profile", False):
            conn.execute("UPDATE profiles SET facts=? WHERE session_id=?", (canonical(profile), session_id))
        results = get_results(profile)
        candidates = recommended(results, text)
        question = next_question(candidates, plain(profile), language)
        audit(conn, session_id, "orchestrator", "discover_evaluate", {"query": text, "profile_fields": sorted(profile.keys())}, f"Evaluated {len(candidates)} relevant schemes using deterministic rules.")
        if question:
            reply = ("आपकी बात से कुछ योजनाएँ देखने को मिलीं। पात्रता तय करने के लिए यह जानकारी ज़रूरी है: " + question) if language == "hi" else ("I found a few schemes to explore. To check the published criteria, one useful question is: " + question)
        else:
            reply = ("आपकी जानकारी के आधार पर संभावित योजनाएँ दिखाई गई हैं। यह सरकारी पात्रता का अंतिम निर्णय नहीं है।") if language == "hi" else "Here are schemes matching your stated interest. This is decision support, not an official eligibility decision."
        conn.execute("INSERT INTO messages(session_id, role, text, created_at) VALUES(?,?,?,?)", (session_id, "assistant", reply, now()))
        selected = {r["scheme_id"] for r in candidates}
        scheme_data = [public_scheme(s, language) for s in SCHEMES if s["id"] in selected]
        chosen_results = candidates
    steps = [
        {"agent": "INTAKE", "status": "done", "message": "Recorded only facts stated in your message."},
        {"agent": "DISCOVERY", "status": "done", "message": f"Found {len(scheme_data)} relevant sample schemes."},
        {"agent": "ELIGIBILITY", "status": "done", "message": "Evaluated structured rules; missing facts remain UNKNOWN."},
        {"agent": "VERIFICATION", "status": "review", "message": "Official sources are linked. Live page freshness has not been checked."},
        {"agent": "PLANNER", "status": "done", "message": "Shared documents are grouped as an initial guide, not an application checklist."},
    ]
    docs: dict[str, set[str]] = {}
    for s in scheme_data:
        for d in s["documents"]:
            docs.setdefault(d, set()).add(s["name"])
    plan = [{"document": d.replace("_", " ").title(), "unlocks": sorted(names), "where": "Confirm with the scheme portal or your local e-Mitra / CSC; details and fees vary."} for d, names in sorted(docs.items(), key=lambda item: (-len(item[1]), item[0]))]
    return {"reply": reply, "language": language, "profile": profile, "schemes": scheme_data, "results": chosen_results, "next_question": question, "trace": steps, "plan": plan, "notice": "Results are based on seed rules and user-stated facts. They are not approval or an official record check."}


@app.post("/api/session/{session_id}/consent")
def set_consent(session_id: str, data: ConsentIn) -> dict[str, Any]:
    if data.action not in {"save_profile", "create_reminder", "submit_application_sim"}:
        raise HTTPException(400, "Unknown action.")
    with connect() as conn:
        session, _ = load_session(conn, session_id)
        consents = json.loads(session["consents"])
        consents[data.action] = data.granted
        conn.execute("UPDATE sessions SET consents=? WHERE id=?", (canonical(consents), session_id))
        audit(conn, session_id, "consent_guard", "set_consent", {"action": data.action, "granted": data.granted}, f"Consent {'granted' if data.granted else 'not granted'} for {data.action}.")
    return {"action": data.action, "granted": data.granted, "consents": consents}


@app.post("/api/session/{session_id}/reminders")
def create_reminder(session_id: str, data: ReminderIn) -> dict[str, str]:
    reminder_id = str(uuid.uuid4())
    with connect() as conn:
        session, _ = load_session(conn, session_id)
        consents = json.loads(session["consents"])
        if not consents.get("create_reminder", False):
            raise HTTPException(403, detail={"code": "CONSENT_REQUIRED", "action": "create_reminder", "message": "Ask for and record consent before creating a reminder."})
        conn.execute("INSERT INTO reminders(id, session_id, text, when_at, verified) VALUES(?,?,?,?,0)", (reminder_id, session_id, data.text, data.when))
        readback = conn.execute("SELECT text, when_at FROM reminders WHERE id=?", (reminder_id,)).fetchone()
        verified = bool(readback and readback["text"] == data.text and readback["when_at"] == data.when)
        conn.execute("UPDATE reminders SET verified=? WHERE id=?", (int(verified), reminder_id))
        audit(conn, session_id, "tracker", "create_reminder", {"reminder_id": reminder_id, "text": data.text, "when": data.when}, "Reminder created and read-back verified.")
    return {"reminder_id": reminder_id, "verified": str(verified).lower(), "status": "simulated locally; no notification is sent"}


@app.get("/api/audit/{session_id}")
def audit_entries(session_id: str) -> dict[str, Any]:
    with connect() as conn:
        load_session(conn, session_id)
        rows = [dict(row) for row in conn.execute("SELECT seq, ts, agent, tool, input_hash, output_summary, prev_hash, hash FROM audit WHERE session_id=? ORDER BY seq", (session_id,))]
    return {"session_id": session_id, "entries": rows}


@app.get("/api/audit/verify/{session_id}")
def verify_audit(session_id: str) -> dict[str, Any]:
    with connect() as conn:
        load_session(conn, session_id)
        rows = [dict(row) for row in conn.execute("SELECT ts, session_id, agent, tool, input_hash, output_summary, prev_hash, hash FROM audit WHERE session_id=? ORDER BY seq", (session_id,))]
    previous = "0" * 64
    for index, row in enumerate(rows):
        if row["prev_hash"] != previous:
            return {"valid": False, "checked": index, "reason": "previous hash does not match"}
        entry = {key: row[key] for key in ("ts", "session_id", "agent", "tool", "input_hash", "output_summary", "prev_hash")}
        digest = hashlib.sha256((previous + canonical(entry)).encode()).hexdigest()
        if digest != row["hash"]:
            return {"valid": False, "checked": index, "reason": "entry hash does not match"}
        previous = digest
    return {"valid": True, "checked": len(rows), "message": "Audit chain verified."}


# In the single-container cloud deployment, serve the built React app from FastAPI.
# Local Vite and the Docker Compose Nginx setup serve the frontend separately.
STATIC_DIR = Path(os.environ.get("SAATHI_STATIC_DIR", ROOT.parent / "static"))
if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="frontend")
