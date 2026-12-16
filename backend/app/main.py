from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles

from .engine import evaluate_scheme, next_question
from .assistant import redact_identifiers, respond as respond_with_ai

ROOT = Path(__file__).parent
DB_PATH = Path(os.environ.get("SAATHI_DB", ROOT.parent / "saathi.sqlite3"))
SCHEMES: list[dict[str, Any]] = json.loads((ROOT / "schemes.json").read_text(encoding="utf-8"))
AI_SESSION_DAILY_LIMIT = 30

INDIAN_STATES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Andhra Pradesh", ("andhra pradesh", "आंध्र प्रदेश")),
    ("Arunachal Pradesh", ("arunachal pradesh", "अरुणाचल प्रदेश")),
    ("Assam", ("assam", "असम")),
    ("Bihar", ("bihar", "बिहार")),
    ("Chhattisgarh", ("chhattisgarh", "chattisgarh", "छत्तीसगढ़", "छत्तीसगढ़")),
    ("Goa", ("goa", "गोवा")),
    ("Gujarat", ("gujarat", "गुजरात")),
    ("Haryana", ("haryana", "हरियाणा")),
    ("Himachal Pradesh", ("himachal pradesh", "हिमाचल प्रदेश")),
    ("Jharkhand", ("jharkhand", "झारखंड")),
    ("Karnataka", ("karnataka", "कर्नाटक")),
    ("Kerala", ("kerala", "केरल")),
    ("Madhya Pradesh", ("madhya pradesh", "मध्य प्रदेश")),
    ("Maharashtra", ("maharashtra", "महाराष्ट्र")),
    ("Manipur", ("manipur", "मणिपुर")),
    ("Meghalaya", ("meghalaya", "मेघालय")),
    ("Mizoram", ("mizoram", "मिज़ोरम", "मिजोरम")),
    ("Nagaland", ("nagaland", "नागालैंड")),
    ("Odisha", ("odisha", "orissa", "ओडिशा")),
    ("Punjab", ("punjab", "पंजाब")),
    ("Rajasthan", ("rajasthan", "राजस्थान")),
    ("Sikkim", ("sikkim", "सिक्किम")),
    ("Tamil Nadu", ("tamil nadu", "तमिलनाडु")),
    ("Telangana", ("telangana", "तेलंगाना")),
    ("Tripura", ("tripura", "त्रिपुरा")),
    ("Uttar Pradesh", ("uttar pradesh", "उत्तर प्रदेश")),
    ("Uttarakhand", ("uttarakhand", "uttaranchal", "उत्तराखंड", "उत्तराखण्ड")),
    ("West Bengal", ("west bengal", "पश्चिम बंगाल")),
    ("Andaman and Nicobar Islands", ("andaman and nicobar islands", "अंडमान और निकोबार द्वीपसमूह")),
    ("Chandigarh", ("chandigarh", "चंडीगढ़", "चंडीगढ़")),
    ("Dadra and Nagar Haveli and Daman and Diu", ("dadra and nagar haveli and daman and diu", "दादरा और नगर हवेली और दमन और दीव")),
    ("Delhi", ("delhi", "nct of delhi", "दिल्ली")),
    ("Jammu and Kashmir", ("jammu and kashmir", "जम्मू और कश्मीर")),
    ("Ladakh", ("ladakh", "लद्दाख")),
    ("Lakshadweep", ("lakshadweep", "लक्षद्वीप")),
    ("Puducherry", ("puducherry", "pondicherry", "पुदुचेरी")),
)


def match_indian_state(text: str) -> str | None:
    """Return the last explicitly mentioned Indian state/UT in a string."""
    found: list[tuple[int, str]] = []
    for canonical_name, aliases in INDIAN_STATES:
        for alias in aliases:
            pattern = re.compile(rf"(?<!\w){re.escape(alias)}(?!\w)", re.IGNORECASE) if alias.isascii() else re.compile(re.escape(alias), re.IGNORECASE)
            match = pattern.search(text)
            if match:
                found.append((match.start(), canonical_name))
    return max(found, default=(0, None), key=lambda item: item[0])[1]


def request_is_secure(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().casefold()
    return request.url.scheme == "https" or forwarded == "https"

app = FastAPI(title="Scheme Saathi API", version="1.0.0", description="A deterministic, source-linked benefit discovery MVP. This service does not grant or submit benefits.")
app.add_middleware(CORSMiddleware, allow_origins=[origin for origin in os.environ.get("SAATHI_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if origin], allow_methods=["GET", "POST", "DELETE", "OPTIONS"], allow_headers=["*"])


@app.middleware("http")
async def prevent_private_api_caching(request: Request, call_next: Any) -> Response:
    response = await call_next(request)
    if request.url.path.startswith(("/api/auth", "/api/session", "/api/audit")):
        response.headers["Cache-Control"] = "no-store"
    return response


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
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, password_salt TEXT NOT NULL, password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS auth_sessions(id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, token_hash TEXT NOT NULL UNIQUE, expires_at TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, language TEXT NOT NULL DEFAULT 'en', created_at TEXT NOT NULL, consents TEXT NOT NULL DEFAULT '{}', user_id TEXT REFERENCES users(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS profiles(session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, facts TEXT NOT NULL DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, role TEXT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, ts TEXT NOT NULL, agent TEXT NOT NULL, tool TEXT NOT NULL, input_hash TEXT NOT NULL, output_summary TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reminders(id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, text TEXT NOT NULL, when_at TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS ai_usage(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, created_at TEXT NOT NULL);
        """)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(sessions)")}
        if "user_id" not in columns:
            conn.execute("ALTER TABLE sessions ADD COLUMN user_id TEXT REFERENCES users(id) ON DELETE CASCADE")
        conn.execute("DELETE FROM auth_sessions WHERE expires_at<=?", (now(),))


class NewSession(BaseModel):
    language: str = "en"


class AccountIn(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=128)


class LoginIn(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    password: str = Field(min_length=1, max_length=128)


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


AUTH_COOKIE = "saathi_auth"
AUTH_TTL = timedelta(days=30)
PASSWORD_ITERATIONS = 310_000


def password_hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS).hex()


def authenticated_user(conn: sqlite3.Connection, request: Request) -> sqlite3.Row:
    token = request.cookies.get(AUTH_COOKIE)
    if not token:
        raise HTTPException(401, "Please sign in to continue.")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    row = conn.execute(
        "SELECT users.id, users.username FROM auth_sessions JOIN users ON users.id=auth_sessions.user_id WHERE auth_sessions.token_hash=? AND auth_sessions.expires_at>?",
        (token_hash, now()),
    ).fetchone()
    if not row:
        raise HTTPException(401, "Your sign-in has expired. Please sign in again.")
    return row


def require_owned_session(conn: sqlite3.Connection, session_id: str, request: Request) -> tuple[sqlite3.Row, dict[str, Any]]:
    user = authenticated_user(conn, request)
    session, profile = load_session(conn, session_id)
    if session["user_id"] != user["id"]:
        raise HTTPException(404, "Conversation not found.")
    return session, profile


def issue_auth_cookie(conn: sqlite3.Connection, response: Response, user_id: str, request: Request) -> None:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + AUTH_TTL
    conn.execute(
        "INSERT INTO auth_sessions(id,user_id,token_hash,expires_at,created_at) VALUES(?,?,?,?,?)",
        (str(uuid.uuid4()), user_id, hashlib.sha256(token.encode("utf-8")).hexdigest(), expires.isoformat(), now()),
    )
    response.set_cookie(
        AUTH_COOKIE, token, max_age=int(AUTH_TTL.total_seconds()), httponly=True,
        secure=request_is_secure(request), samesite="lax", path="/",
    )


def public_user(user: sqlite3.Row) -> dict[str, str]:
    return {"id": user["id"], "username": user["username"]}


def extract_explicit_facts(text: str, facts: dict[str, Any], previous_question: str = "") -> dict[str, Any]:
    """Small, quote-backed demo extractor; never infers income, caste or eligibility."""
    t = text.casefold()
    prior = previous_question.casefold()
    updates: dict[str, Any] = {}
    quote = text[:240]
    state_context = bool(re.search(r"\b(?:live|living|reside|resident|based)\b|\bmy state\b|\b(?:i am|i'm|we are|we're|my family is) from\b", t)) or any(
        phrase in t for phrase in ("मेरा राज्य", "मेरे राज्य", "में रहता", "में रहती", "में रहते", "में रहने")
    ) or "which state" in prior or "किस राज्य" in prior
    mentioned_state = match_indian_state(text)
    if mentioned_state and state_context:
        updates["location_state"] = mentioned_state
    elif mentioned_state and ("state" in prior or "राज्य" in prior):
        # The chatbot often asks for the state first, so a one-word answer is explicit in context.
        updates["location_state"] = mentioned_state
    if any(word in t for word in ("village", "rural", "गाँव", "गांव", "ग्रामीण")):
        updates["area_type"] = "rural"
    elif "urban" in t or "शहर" in t:
        updates["area_type"] = "urban"
    if any(word in t for word in ("farmer", "farming", "farm", "किसान", "खेती")):
        updates["intent"] = "agriculture"
    if any(word in t for word in ("health", "hospital", "medical", "स्वास्थ्य", "अस्पताल")):
        updates["intents"] = sorted(set(facts.get("intents", []) + ["health"]))
    if any(word in t for word in ("school", "daughter", "girl child", "बेटी", "स्कूल")):
        updates["intents"] = sorted(set(facts.get("intents", []) + ["education"]))
    if any(word in t for word in ("pension", "widow", "विधवा", "पेंशन")):
        updates["intents"] = sorted(set(facts.get("intents", []) + ["social_security"]))
    no_land = bool(re.search(
        r"\b(?:no|without)\s+(?:(?:any|cultivable|agricultural|farm)\s+)*(?:land|farmland)\b|"
        r"\b(?:have|own)\s+no\s+(?:(?:cultivable|agricultural|farm)\s+)*(?:land|farmland)\b|"
        r"\b(?:do not|don't|does not|doesn't|did not|didn't)\s+(?:have|own)\s+(?:any\s+)?(?:(?:cultivable|agricultural|farm)\s+)*(?:land|farmland)\b",
        t,
    )) or any(phrase in t for phrase in ("जमीन नहीं", "ज़मीन नहीं", "भूमि नहीं", "खेत नहीं है"))
    has_land = bool(re.search(r"\b(?:have|has|own|owns)\s+(?:a\s+|any\s+)?(?:piece of\s+)?(?:(?:cultivable|agricultural|farm)\s+)*(?:land|farmland)\b", t)) or any(
        phrase in t for phrase in ("जमीन है", "ज़मीन है", "भूमि है", "खेत है")
    )
    if no_land:
        updates["has_land"] = False
    elif has_land:
        updates["has_land"] = True
    ages = re.search(r"\b(?:my (?:daughter|girl|child) is|girl child is|daughter is|child is)\s+(\d{1,2})\b", t)
    if not ages:
        ages = re.search(r"\b(?:girl|daughter|child)\s+(?:aged|age)\s*(\d{1,2})\b", t)
    if ages:
        updates["girl_child_age"] = int(ages.group(1))
        updates["child_under_10"] = int(ages.group(1)) < 10
    job_card_negative = bool(re.search(
        r"\b(?:no|without)\s+(?:a\s+|any\s+)?job[- ]card\b|"
        r"\b(?:do not|don't|does not|doesn't|did not|didn't)\s+(?:have|hold)\s+(?:a\s+|any\s+)?job[- ]card\b",
        t,
    )) or "जॉब कार्ड नहीं" in t
    job_card_positive = bool(re.search(r"\b(?:have|has|hold|holds|possess)\s+(?:a\s+|the\s+|any\s+)?job[- ]card\b", t)) or "जॉब कार्ड है" in t
    if job_card_negative:
        updates["job_card"] = False
    elif job_card_positive:
        updates["job_card"] = True
    yes = bool(re.match(r"^\s*(?:yes|yeah|yep|correct|true|हाँ|हां|जी|सही)(?:\b|[,!.]|$)", t))
    no = bool(re.match(r"^\s*(?:no|nope|not|false|नहीं|ना|जी नहीं)(?:\b|[,!.]|$)", t))
    if yes or no:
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
        elif "applicant a woman" in prior or "आवेदक महिला" in prior:
            contextual = "is_woman"
        if contextual:
            updates[contextual] = (not yes) if contextual == "child_under_10" else yes
    woman_negative = bool(re.search(r"\b(?:i am not|i'm not|not a|not an)\s+(?:a\s+)?(?:woman|female)\b", t)) or any(
        phrase in t for phrase in ("महिला नहीं", "स्त्री नहीं", "औरत नहीं")
    )
    woman_positive = bool(re.search(r"\b(?:i am|i'm|applicant is)\s+(?:a\s+)?(?:woman|female)\b", t)) or any(
        phrase in t for phrase in ("मैं महिला हूँ", "मैं महिला हूं", "मैं स्त्री हूँ", "मैं स्त्री हूं")
    )
    if woman_negative:
        updates["is_woman"] = False
    elif woman_positive:
        updates["is_woman"] = True
    for key, value in updates.items():
        if key in ("intent", "intents"):
            facts[key] = value
        else:
            facts[key] = {"value": value, "source": "user_said", "quote": quote, "turn_id": None}
    return facts


def plain(profile: dict[str, Any]) -> dict[str, Any]:
    return {key: (value.get("value") if isinstance(value, dict) and "value" in value else value) for key, value in profile.items()}


def get_results(profile: dict[str, Any]) -> list[dict[str, Any]]:
    facts = plain(profile)
    return [evaluate_scheme_record(scheme, facts) for scheme in SCHEMES]


TOPIC_SCHEMES = {
    "agriculture": {"pm-kisan", "mgnrega"},
    "health": {"pm-jay"},
    "education": {"sukanya", "palanhar"},
    "social_security": {"nsap"},
    "maternity": {"pmmvy"},
    "housing": {"awas"},
}
SCHEME_TERMS = {
    "pm-kisan": ("pm-kisan", "pm kisan", "kisan samman"),
    "pm-jay": ("pm-jay", "pmjay", "ayushman", "आयुष्मान"),
    "awas": ("awas yojana", "pmay-g", "pmayg", "ग्रामीण आवास"),
    "sukanya": ("sukanya", "सुकन्या"),
    "palanhar": ("palanhar", "पालनहार"),
    "nsap": ("nsap", "old age pension", "widow pension", "वृद्धावस्था पेंशन"),
    "mgnrega": ("mgnrega", "मनरेगा"),
    "pmmvy": ("pmmvy", "matru vandana", "मातृ वंदना"),
}
TOPIC_TERMS = {
    "agriculture": ("farmer", "farming", "farm", "kisan", "agriculture", "land", "किसान", "खेती", "ज़मीन", "जमीन"),
    "health": ("health", "hospital", "medical", "स्वास्थ्य", "अस्पताल"),
    "education": ("school", "school fee", "education", "daughter", "girl child", "child", "scholarship", "बेटी", "स्कूल", "पढ़ाई", "शिक्षा"),
    "social_security": ("pension", "widow", "elderly", "पेंशन", "विधवा", "वृद्ध"),
    "maternity": ("pregnan", "matern", "birth", "मातृत्व", "गर्भ"),
    "housing": ("housing", "house", "home", "आवास", "घर"),
}


def topic_for(text: str) -> str | None:
    t = text.casefold()
    for topic, terms in TOPIC_TERMS.items():
        if any(term in t for term in terms):
            return topic
    return None


def recommended(results: list[dict[str, Any]], query: str, context: str = "") -> list[dict[str, Any]]:
    """Keep the current topic for follow-up questions, unless the user names a new one."""
    t = query.casefold()
    ids = {scheme_id for scheme_id, terms in SCHEME_TERMS.items() if any(term in t for term in terms)}
    context_ids = {scheme_id for scheme_id, terms in SCHEME_TERMS.items() if any(term in context.casefold() for term in terms)}
    topic = topic_for(query) or topic_for(context)
    if ids:
        selected = ids
    elif context_ids:
        selected = context_ids
    elif topic:
        selected = TOPIC_SCHEMES[topic]
    else:
        selected = set()
    return [r for r in results if r["scheme_id"] in selected]


DOCUMENT_LABELS = {
    "child_documents": "child identity, age, and schooling documents",
    "residence_proof": "residence proof",
    "girl_birth_certificate": "the girl child’s birth certificate",
    "guardian_identity": "guardian identity proof",
    "land_records": "land records",
    "bank_passbook": "bank passbook or account details",
    "beneficiary_lookup": "beneficiary or household eligibility check",
    "identity_proof": "identity proof",
    "household_verification": "household verification documents",
    "age_or_category_proof": "age or category proof",
    "job_card": "MGNREGA job card",
    "pregnancy_registration": "pregnancy registration record",
}
HINDI_DOCUMENT_LABELS = {
    "child_documents": "बच्चे की पहचान, उम्र और पढ़ाई के दस्तावेज़",
    "residence_proof": "निवास प्रमाण",
    "girl_birth_certificate": "लड़की का जन्म प्रमाणपत्र",
    "guardian_identity": "अभिभावक का पहचान प्रमाण",
    "land_records": "भूमि रिकॉर्ड",
    "bank_passbook": "बैंक पासबुक या खाते का विवरण",
    "beneficiary_lookup": "लाभार्थी या परिवार की पात्रता जाँच",
    "identity_proof": "पहचान प्रमाण",
    "household_verification": "परिवार सत्यापन के दस्तावेज़",
    "age_or_category_proof": "उम्र या श्रेणी का प्रमाण",
    "job_card": "मनरेगा जॉब कार्ड",
    "pregnancy_registration": "गर्भावस्था पंजीकरण रिकॉर्ड",
}


def answer_question(query: str, language: str, schemes: list[dict[str, Any]]) -> str | None:
    """Answer common informational follow-ups from the curated scheme records."""
    t = query.casefold()
    asks_documents = any(term in t for term in ("document", "paperwork", "papers", "what do i need", "दस्तावेज़", "दस्तावेज", "कागज़", "कागज"))
    asks_application = any(term in t for term in ("apply", "application", "where do i", "how do i get", "आवेदन", "कहाँ से मिलेगा"))
    asks_benefit = any(term in t for term in ("how much", "benefit", "amount", "कितना पैसा", "कितनी राशि", "क्या लाभ"))
    if not (asks_documents or asks_application or asks_benefit):
        return None
    if not schemes:
        return "किस योजना की जानकारी चाहिए? योजना का नाम बताइए।" if language == "hi" else "Which scheme do you mean? Tell me its name and I’ll look up its listed details."

    if language == "hi":
        parts = []
        for scheme in schemes:
            name = scheme["name"]["hi"]
            if asks_documents:
                parts.append(f"{name}: दस्तावेज़ सूची की अलग स्रोत-जाँच बाकी है। आधिकारिक निर्देश देखें: {scheme.get('application_url', '')}")
            if asks_application:
                parts.append(f"{name} के आवेदन और ताज़ा निर्देश आधिकारिक पोर्टल पर देखें: {scheme.get('application_url', '')}")
            if asks_benefit:
                parts.append(f"{name}: लाभ राशि की अलग स्रोत-जाँच बाकी है। आधिकारिक जानकारी देखें: {scheme.get('application_url', '')}")
        parts.append("यह शुरुआती जानकारी है; दस्तावेज़ और पात्रता आधिकारिक पोर्टल या ई-मित्र/CSC से ज़रूर जाँचें।")
        return " ".join(parts)

    parts = []
    for scheme in schemes:
        name = scheme["name"]["en"]
        if asks_documents:
            parts.append(f"For {name}, the document list still needs its own source review. Check the official instructions: {scheme.get('application_url', '')}")
        if asks_application:
            parts.append(f"For {name}, check the official portal for the current application steps: {scheme.get('application_url', '')}")
        if asks_benefit:
            parts.append(f"For {name}, benefit details need their own source review. Check the official information: {scheme.get('application_url', '')}")
    parts.append("This is a starting guide. Confirm current documents and eligibility with the official portal or an e-Mitra/CSC.")
    return " ".join(parts)


def rule_evidence(node: dict[str, Any]) -> list[tuple[str, str | None]]:
    if "field" in node:
        return [(node["field"], node.get("source_span"))]
    return [evidence for key in ("all", "any") for child in node.get(key, []) for evidence in rule_evidence(child)]


def scheme_data_status(item: dict[str, Any]) -> str:
    """Only expose rules as verified when each criterion has recent reviewed evidence."""
    citations = item.get("citations", [])
    if not citations:
        return "DRAFT"
    by_field = {citation.get("field"): citation for citation in citations if citation.get("field")}
    for field, span in rule_evidence(item.get("rules", {})):
        citation = by_field.get(field)
        if not citation or not citation.get("quote_verified") or not citation.get("source_url") or not citation.get("quoted_span"):
            return "DRAFT"
        try:
            verified_at = datetime.fromisoformat(citation["last_verified_at"]).date()
        except (KeyError, TypeError, ValueError):
            return "DRAFT"
        if (datetime.now(timezone.utc).date() - verified_at).days > 90:
            return "DRAFT"
        if span and not span.startswith(f"{citation.get('id')}#"):
            return "DRAFT"
    return "VERIFIED"


def claim_data_status(item: dict[str, Any], claim_type: str) -> str:
    """Rule citations cannot be reused as evidence for benefits or document lists."""
    citations = [c for c in item.get("citations", []) if c.get("claim_type") == claim_type]
    if not citations:
        return "DRAFT"
    today = datetime.now(timezone.utc).date()
    for citation in citations:
        try:
            verified_at = datetime.fromisoformat(citation["last_verified_at"]).date()
        except (KeyError, TypeError, ValueError):
            return "DRAFT"
        if not citation.get("quote_verified") or not citation.get("source_url") or not citation.get("quoted_span") or (today - verified_at).days > 90:
            return "DRAFT"
    return "VERIFIED"


def evaluate_scheme_record(item: dict[str, Any], facts: dict[str, Any]) -> dict[str, Any]:
    result = evaluate_scheme(item, facts)
    status = scheme_data_status(item)
    result["data_status"] = status
    if status == "DRAFT":
        result["status"] = "UNKNOWN"
        result["missing_fields"] = []
        result["explanation"] = "The scheme's rule sources need human review; this demo cannot assess the rules yet."
    evidence_by_field = {field: span for field, span in rule_evidence(item.get("rules", {}))}
    result["citations"] = [{**c, "source_span": c.get("source_span") or evidence_by_field.get(c.get("field")), "verified_quote": c.get("quote_verified", False)} for c in item.get("citations", [])]
    return result


def public_scheme(item: dict[str, Any], language: str = "en") -> dict[str, Any]:
    evidence_by_field = {field: span for field, span in rule_evidence(item.get("rules", {}))}
    citations = [{**c, "source_span": c.get("source_span") or evidence_by_field.get(c.get("field")), "verified_quote": c.get("quote_verified", False)} for c in item["citations"]]
    status = scheme_data_status(item)
    benefit_status = claim_data_status(item, "benefit")
    document_status = claim_data_status(item, "documents")
    public = {**item, "data_status": status, "benefit_status": benefit_status, "document_status": document_status, "source_status": "reviewed" if status == "VERIFIED" else "needs_review", "name": item["name"].get(language, item["name"]["en"]), "benefit_summary": item["benefit_summary"].get(language, item["benefit_summary"]["en"]) if benefit_status == "VERIFIED" else ("लाभ की जानकारी समीक्षा में है।" if language == "hi" else "Benefit details are awaiting a claim-specific source review."), "citations": citations}
    if document_status == "DRAFT":
        public["documents"] = []
        public["required_documents"] = []
    return public


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "scheme-saathi", "eligibility": "deterministic", "ai_available": bool(os.environ.get("OPENAI_API_KEY", "").strip())}


@app.post("/api/auth/register", status_code=201)
def register_account(data: AccountIn, request: Request, response: Response) -> dict[str, Any]:
    username = data.username.strip().lower()
    salt = secrets.token_bytes(16)
    user_id = str(uuid.uuid4())
    with connect() as conn:
        try:
            conn.execute(
                "INSERT INTO users(id,username,password_salt,password_hash,created_at) VALUES(?,?,?,?,?)",
                (user_id, username, salt.hex(), password_hash(data.password, salt), now()),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, "That username is already in use.") from exc
        user = conn.execute("SELECT id,username FROM users WHERE id=?", (user_id,)).fetchone()
        issue_auth_cookie(conn, response, user_id, request)
    return {"user": public_user(user)}


@app.post("/api/auth/login")
def login_account(data: LoginIn, request: Request, response: Response) -> dict[str, Any]:
    username = data.username.strip().lower()
    with connect() as conn:
        row = conn.execute("SELECT id,username,password_salt,password_hash FROM users WHERE username=? COLLATE NOCASE", (username,)).fetchone()
        salt = bytes.fromhex(row["password_salt"]) if row else b"saathi-invalid-login"
        candidate = password_hash(data.password, salt)
        valid = hmac.compare_digest(candidate, row["password_hash"] if row else "0" * 64)
        if not valid:
            raise HTTPException(401, "Username or password is incorrect.")
        issue_auth_cookie(conn, response, row["id"], request)
    return {"user": {"id": row["id"], "username": row["username"]}}


@app.get("/api/auth/me")
def who_am_i(request: Request) -> dict[str, Any]:
    with connect() as conn:
        user = authenticated_user(conn, request)
    return {"user": public_user(user)}


@app.post("/api/auth/logout")
def logout_account(request: Request, response: Response) -> dict[str, bool]:
    token = request.cookies.get(AUTH_COOKIE)
    if token:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with connect() as conn:
            conn.execute("DELETE FROM auth_sessions WHERE token_hash=?", (token_hash,))
    response.delete_cookie(AUTH_COOKIE, path="/", httponly=True, secure=request_is_secure(request), samesite="lax")
    return {"ok": True}


@app.delete("/api/session/{session_id}")
def delete_session(session_id: str, request: Request) -> Response:
    with connect() as conn:
        require_owned_session(conn, session_id, request)
        conn.execute("DELETE FROM sessions WHERE id=?", (session_id,))
    return Response(status_code=204)


@app.get("/api/schemes")
def list_schemes(language: str = "en") -> dict[str, Any]:
    return {"schemes": [public_scheme(s, language) for s in SCHEMES], "count": len(SCHEMES), "data_status": "seeded official source links; source freshness varies and must be checked on the linked portal"}


@app.post("/api/session")
def create_session(data: NewSession, request: Request) -> dict[str, str]:
    session_id = str(uuid.uuid4())
    lang = "hi" if data.language.casefold().startswith("hi") else "en"
    with connect() as conn:
        user = authenticated_user(conn, request)
        existing = conn.execute("SELECT id,language FROM sessions WHERE user_id=? ORDER BY created_at DESC LIMIT 1", (user["id"],)).fetchone()
        if existing:
            return {"session_id": existing["id"], "language": existing["language"]}
        conn.execute("INSERT INTO sessions(id, language, created_at, user_id) VALUES(?,?,?,?)", (session_id, lang, now(), user["id"]))
        conn.execute("INSERT INTO profiles(session_id, facts) VALUES(?, '{}')", (session_id,))
        audit(conn, session_id, "intake", "create_session", {}, "New private discovery session created.")
    return {"session_id": session_id, "language": lang}


@app.get("/api/session/{session_id}/state")
def state(session_id: str, request: Request) -> dict[str, Any]:
    with connect() as conn:
        session, profile = require_owned_session(conn, session_id, request)
        messages = [dict(m) for m in conn.execute("SELECT role, text, created_at FROM messages WHERE session_id=? ORDER BY id", (session_id,))]
        consents = json.loads(session["consents"])
    results = get_results(profile)
    return {"session_id": session_id, "language": session["language"], "profile": profile, "results": results, "messages": messages, "consents": consents, "decision_notice": "Decision support only. Final eligibility is determined by the scheme authority."}


@app.post("/api/session/{session_id}/profile")
def update_profile(session_id: str, data: ProfileIn, request: Request) -> dict[str, Any]:
    allowed = {"has_land", "institutional_landholder", "pmkisan_exclusion", "child_under_10", "girl_child_age", "location_state", "area_type", "scheme_registry_match", "unskilled_work_willing", "job_card", "is_woman", "pregnancy_count", "has_bank_account"}
    if data.field not in allowed:
        raise HTTPException(400, "This field cannot be set by the prototype.")
    boolean_fields = {"has_land", "institutional_landholder", "pmkisan_exclusion", "child_under_10", "scheme_registry_match", "unskilled_work_willing", "job_card", "is_woman", "has_bank_account"}
    if data.field in boolean_fields and type(data.value) is not bool:
        raise HTTPException(422, "Expected a yes/no answer for this field.")
    if data.field == "girl_child_age" and (type(data.value) is not int or not 0 <= data.value <= 18):
        raise HTTPException(422, "Age must be a whole number from 0 to 18.")
    if data.field == "pregnancy_count" and (type(data.value) is not int or not 1 <= data.value <= 20):
        raise HTTPException(422, "Birth count must be a whole number from 1 to 20.")
    if data.field == "location_state" and (not isinstance(data.value, str) or not data.value.strip() or len(data.value) > 60):
        raise HTTPException(422, "State must be a name up to 60 characters.")
    if data.field == "area_type" and (not isinstance(data.value, str) or data.value not in {"rural", "urban"}):
        raise HTTPException(422, "Area type must be rural or urban.")
    value = data.value
    if data.field == "location_state":
        value = match_indian_state(value.strip()) or value.strip().title()
    with connect() as conn:
        session, profile = require_owned_session(conn, session_id, request)
        if not json.loads(session["consents"]).get("save_profile", False):
            raise HTTPException(403, detail={"code": "CONSENT_REQUIRED", "action": "save_profile", "message": "Ask for and record consent before saving profile changes."})
        profile[data.field] = {"value": value, "source": "user_said", "quote": f"User explicitly answered {data.field}.", "turn_id": None}
        if data.field == "girl_child_age":
            profile["child_under_10"] = {"value": value < 10, "source": "user_said", "quote": f"User stated the girl child is {value}.", "turn_id": None}
        conn.execute("UPDATE profiles SET facts=? WHERE session_id=?", (canonical(profile), session_id))
        audit(conn, session_id, "intake", "record_explicit_answer", {"field": data.field, "value": data.value}, f"Recorded an explicit answer for {data.field}.")
    return {"profile": profile, "results": get_results(profile)}


@app.post("/api/session/{session_id}/message")
def send_message(session_id: str, data: MessageIn, request: Request) -> dict[str, Any]:
    text = redact_identifiers(data.text.strip())
    if not text:
        raise HTTPException(422, "Please enter a message.")
    detected_language = "hi" if re.search(r"[\u0900-\u097f]", text) else "en"
    language = data.language.casefold() if data.language and data.language.casefold() in {"en", "hi"} else detected_language
    with connect() as conn:
        session, saved_profile = require_owned_session(conn, session_id, request)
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
        prior_context = next((message["text"] for message in reversed(history[:-1]) if message["role"] == "user" and (topic_for(message["text"]) or any(any(term in message["text"].casefold() for term in terms) for terms in SCHEME_TERMS.values()))), "")
        candidates = recommended(results, text, prior_context)
        question = next_question(candidates, plain(profile), language)
        selected = {r["scheme_id"] for r in candidates}
        relevant_schemes = [scheme for scheme in SCHEMES if scheme["id"] in selected]
        reviewed_schemes = [scheme for scheme in relevant_schemes if scheme_data_status(scheme) == "VERIFIED"]
        direct_answer = answer_question(text, language, reviewed_schemes)
        if relevant_schemes and not reviewed_schemes and direct_answer:
            if language == "hi":
                direct_answer = "इस योजना की जानकारी अभी स्रोत समीक्षा में है। कृपया आधिकारिक पेज पर ताज़ा नियम देखें: " + " ".join(scheme["application_url"] for scheme in relevant_schemes)
            else:
                direct_answer = "This scheme record still needs source review. Please check its official page for current rules: " + " ".join(scheme["application_url"] for scheme in relevant_schemes)
        conn.commit()
        ai_trace: list[dict[str, str]] = []
        ai_mode = False
        ai_latency_ms = 0
        ai_tool_count = 0
        ai_enabled = consents.get("ai_assistance", False) and bool(os.environ.get("OPENAI_API_KEY", "").strip())
        if ai_enabled:
            cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
            recent_ai_calls = conn.execute("SELECT COUNT(*) AS total FROM ai_usage WHERE session_id=? AND created_at>=?", (session_id, cutoff)).fetchone()["total"]
            ai_enabled = recent_ai_calls < AI_SESSION_DAILY_LIMIT
        if ai_enabled:
            def search_tool(query: str) -> dict[str, Any]:
                q = query.casefold()
                scored = []
                for item in SCHEMES:
                    haystack = " ".join([item["id"], item["name"]["en"], item["name"]["hi"], item["benefit_summary"]["en"], *item.get("documents", [])]).casefold()
                    score = sum(1 for token in re.findall(r"[\w\u0900-\u097f]+", q) if len(token) > 2 and token in haystack)
                    if score:
                        scored.append((score, item))
                selected_items = [item for _, item in sorted(scored, key=lambda pair: pair[0], reverse=True)[:4]] or relevant_schemes[:4]
                return {"schemes": [{"id": item["id"], "name": item["name"][language], "summary": public_scheme(item, language)["benefit_summary"], "official_url": item["application_url"], "data_status": scheme_data_status(item), "citations": public_scheme(item, language)["citations"]} for item in selected_items]}

            by_id = {item["id"]: item for item in SCHEMES}
            def evaluation_tool(scheme_id: str) -> dict[str, Any]:
                item = by_id.get(scheme_id)
                if not item:
                    return {"error": "Unknown scheme id."}
                result = evaluate_scheme_record(item, plain(profile))
                return {"scheme": item["name"][language], "eligibility": result["status"], "data_status": result["data_status"], "missing_facts": result["missing_fields"], "explanation": result["explanation"], "citations": result["citations"], "official_url": item["application_url"]}
            def checklist_tool(scheme_id: str) -> dict[str, Any]:
                item = by_id.get(scheme_id)
                if not item:
                    return {"error": "Unknown scheme id."}
                public = public_scheme(item, language)
                return {"scheme": item["name"][language], "starter_documents": public["documents"], "data_status": public["data_status"], "document_status": public["document_status"], "official_url": item["application_url"], "citations": public["citations"]}
            history_for_ai = [{"role": row["role"], "text": row["text"]} for row in history]
            ai_reply, ai_trace, ai_tool_count, ai_latency_ms = respond_with_ai(history_for_ai, search_schemes=search_tool, evaluate_eligibility=evaluation_tool, get_document_checklist=checklist_tool)
            if ai_reply:
                reply = ai_reply
                ai_mode = True
                conn.execute("INSERT INTO ai_usage(session_id, created_at) VALUES(?,?)", (session_id, now()))
        audit(conn, session_id, "orchestrator", "discover_evaluate", {"query": text, "profile_fields": sorted(profile.keys())}, f"Evaluated {len(candidates)} relevant schemes using deterministic rules.")
        if not ai_mode:
            if direct_answer and question:
                if language == "hi":
                    reply = f"{direct_answer} पात्रता को और स्पष्ट करने के लिए: {question}"
                else:
                    reply = f"{direct_answer} To narrow down the published criteria: {question}"
            elif direct_answer:
                reply = direct_answer
            elif question:
                reply = ("आपकी बात से कुछ योजनाएँ देखने को मिलीं। पात्रता तय करने के लिए यह जानकारी ज़रूरी है: " + question) if language == "hi" else ("I found a few schemes to explore. To check the published criteria, one useful question is: " + question)
            elif not candidates:
                reply = ("मैं स्वास्थ्य, पढ़ाई, किसान सहायता, आवास, पेंशन और मातृत्व सहायता की योजनाएँ खोजने में मदद कर सकता हूँ। आप किस विषय से शुरू करना चाहेंगे?") if language == "hi" else "I can help explore support for healthcare, education, farmers, housing, pensions, and maternity. Which would you like to start with?"
            else:
                reply = ("आपकी जानकारी के आधार पर संभावित योजनाएँ दिखाई गई हैं। यह सरकारी पात्रता का अंतिम निर्णय नहीं है।") if language == "hi" else "Here are schemes matching your stated interest. This is decision support, not an official eligibility decision."
        conn.execute("INSERT INTO messages(session_id, role, text, created_at) VALUES(?,?,?,?)", (session_id, "assistant", reply, now()))
        audit(conn, session_id, "assistant", "response_mode", {"mode": "ai" if ai_mode else "rules", "tool_calls": ai_tool_count, "latency_ms": ai_latency_ms}, f"Completed a {'consented AI-assisted' if ai_mode else 'rules-based'} response.")
        scheme_data = [public_scheme(s, language) for s in SCHEMES if s["id"] in selected]
        chosen_results = candidates
    steps = [
        {"agent": "INTAKE", "status": "done", "message": "Recorded only facts stated in your message."},
        {"agent": "DISCOVERY", "status": "done", "message": f"Found {len(scheme_data)} relevant sample schemes."},
        {"agent": "ELIGIBILITY", "status": "done", "message": "Evaluated structured rules; missing facts remain UNKNOWN."},
    ] + ([{"agent": "ASSISTANT", "status": "done", "message": f"Consent-based AI response completed; {ai_tool_count} read-only tool call(s) in {ai_latency_ms} ms."}] + ai_trace if ai_mode else [
        {"agent": "VERIFICATION", "status": "review", "message": "Official sources are linked. Live page freshness has not been checked."},
        {"agent": "PLANNER", "status": "done", "message": "Shared documents are grouped as an initial guide, not an application checklist."},
    ])
    docs: dict[str, set[str]] = {}
    for s in scheme_data:
        if s.get("data_status") != "VERIFIED":
            continue
        for d in s["documents"]:
            docs.setdefault(d, set()).add(s["name"])
    plan = [{"document": d.replace("_", " ").title(), "unlocks": sorted(names), "where": "Confirm with the scheme portal or your local e-Mitra / CSC; details and fees vary."} for d, names in sorted(docs.items(), key=lambda item: (-len(item[1]), item[0]))]
    return {"reply": reply, "language": language, "mode": "ai" if ai_mode else "rules", "profile": profile, "schemes": scheme_data, "results": chosen_results, "next_question": question, "trace": steps, "plan": plan, "notice": "Results are based on seed rules and user-stated facts. They are not approval or an official record check."}


@app.post("/api/session/{session_id}/consent")
def set_consent(session_id: str, data: ConsentIn, request: Request) -> dict[str, Any]:
    if data.action not in {"save_profile", "create_reminder", "submit_application_sim", "ai_assistance"}:
        raise HTTPException(400, "Unknown action.")
    with connect() as conn:
        session, _ = require_owned_session(conn, session_id, request)
        consents = json.loads(session["consents"])
        consents[data.action] = data.granted
        conn.execute("UPDATE sessions SET consents=? WHERE id=?", (canonical(consents), session_id))
        audit(conn, session_id, "consent_guard", "set_consent", {"action": data.action, "granted": data.granted}, f"Consent {'granted' if data.granted else 'not granted'} for {data.action}.")
    return {"action": data.action, "granted": data.granted, "consents": consents}


@app.post("/api/session/{session_id}/reminders")
def create_reminder(session_id: str, data: ReminderIn, request: Request) -> dict[str, str]:
    reminder_id = str(uuid.uuid4())
    with connect() as conn:
        session, _ = require_owned_session(conn, session_id, request)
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
def audit_entries(session_id: str, request: Request) -> dict[str, Any]:
    with connect() as conn:
        require_owned_session(conn, session_id, request)
        rows = [dict(row) for row in conn.execute("SELECT seq, ts, agent, tool, input_hash, output_summary, prev_hash, hash FROM audit WHERE session_id=? ORDER BY seq", (session_id,))]
    return {"session_id": session_id, "entries": rows}


@app.get("/api/audit/verify/{session_id}")
def verify_audit(session_id: str, request: Request) -> dict[str, Any]:
    with connect() as conn:
        require_owned_session(conn, session_id, request)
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
