"""Loopback fixture for CRM reasons, Word report delivery and role-scoped OA reading."""

from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
from urllib.parse import urlsplit

from word_report import make_doc


FIXTURES = Path(__file__).resolve().parent / "fixtures"
RUNTIME = FIXTURES.parent / ".runtime"
ROLES = ("华南区域经理", "售后负责人")
POLICY = "RET-ANALYSIS-2026-V1"
SOURCE = json.loads((FIXTURES / "return-evidence.json").read_text(encoding="utf-8"))
META = {
    "early": ("RPT-HN-20261116-P", "华南退货率上升阶段报告.docx"),
    "reconciled": ("RPT-HN-20261116-F", "华南退货率上升原因分析报告.docx"),
}


class Problem(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def key_from(params):
    if not isinstance(params, dict) or [
        params.get(x) for x in ("region", "base_week", "current_week")
    ] != [SOURCE[x] for x in ("region", "baseline_week", "current_week")]:
        raise Problem(404, "unknown_business_period")
    key = params.get("snapshot")
    if key not in SOURCE["snapshots"]:
        raise Problem(404, "unknown_data_snapshot")
    return key


def evidence(key):
    counts = SOURCE["reason_counts"]
    i = SOURCE["reason_count_columns"].index(key)
    periods = {}
    for name, ix in (("baseline", 0), ("current", i)):
        total = sum(row[ix] for row in counts.values())
        orders = SOURCE["orders"][name]
        coded = total - counts["未编码"][ix]
        periods[name] = {
            "orders": orders,
            "returns": total,
            "rate_pct": round(100 * total / orders, 2),
            "coded_count": coded,
            "coded_pct": round(100 * coded / total, 2),
        }
    raw = SOURCE["snapshots"][key]
    sources = [s for s in SOURCE["sources"] if s["id"] in raw["source_ids"]]
    corroborated = any(
        a["verified_match"]
        and b["verified_match"]
        and a["kind"] == "CRM退货工单"
        and b["kind"] == "门店独立复测"
        and all(a[v] == b[v] for v in ("sku", "batch", "phenomenon"))
        for a in sources
        for b in sources
    )
    ready = all(p["coded_pct"] >= 80 for p in periods.values()) and corroborated
    reasons = []
    for reason, row in counts.items():
        diff = (
            Decimal(row[i]) / Decimal(periods["current"]["orders"])
            - Decimal(row[0]) / Decimal(periods["baseline"]["orders"])
        ) * 100
        reasons.append(
            {
                "reason": reason,
                "baseline_count": row[0],
                "current_count": row[i],
                "delta_pp": float(round(diff, 2)),
            }
        )
    delta = (
        Decimal(periods["current"]["returns"]) / periods["current"]["orders"]
        - Decimal(periods["baseline"]["returns"]) / periods["baseline"]["orders"]
    ) * 100
    return {
        "evidence_ready": ready,
        "as_of": raw["as_of"],
        "periods": periods,
        "delta_pp": float(round(delta, 2)),
        "reason_rate_pp": reasons,
        "sources": [{k: s[k] for k in ("id", "kind", "text")} for s in sources],
        "policy_id": POLICY,
    }


def report_view(row, origin):
    return {
        "report_id": row["report_id"],
        "report_url": origin + "/reports/" + row["report_id"] + ".docx",
        "report_kind": row["kind"],
        "sha256": row["sha256"],
        "summary": json.loads(row["summary"]),
        "generated_at": row["generated_at"],
    }


def get_report(db, key):
    row = db.execute("SELECT * FROM reports WHERE snapshot=?", (key,)).fetchone()
    if not row:
        raise Problem(409, "report_not_generated")
    return row


def event(db, key, name, actor):
    db.execute("INSERT INTO events VALUES (?,?,?,?)", (key, name, actor, now()))


def word(db, key, params, origin, output):
    model = params.get("model_json")
    if isinstance(model, str):
        try:
            model = json.loads(
                re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", model, flags=re.I)
            )
        except ValueError:
            raise Problem(422, "model_output_not_json")
    if not isinstance(model, dict) or any(
        not isinstance(model.get(k), str)
        or not model[k].strip()
        or len(model[k]) > 1700
        for k in ("finding", "explanation", "caveat", "next_step")
    ):
        raise Problem(422, "model_report_fields_missing")
    data = evidence(key)
    ids = model.get("evidence_ids")
    if (
        not isinstance(ids, list)
        or len(ids) > len(data["sources"])
        or not all(
            isinstance(id_, str) and id_ in {s["id"] for s in data["sources"]}
            for id_ in ids
        )
        or len(set(ids)) != len(ids)
    ):
        raise Problem(422, "unknown_source_id")
    if data["evidence_ready"] and not (
        {s["kind"] for s in data["sources"] if s["id"] in ids}
        >= {"CRM退货工单", "门店独立复测"}
    ):
        raise Problem(422, "report_requires_both_sources")
    if POLICY not in str(params.get("policy_chunks", "")) or "80%" not in str(
        params.get("policy_chunks", "")
    ):
        raise Problem(422, "missing_retrieved_policy")
    existing = db.execute("SELECT * FROM reports WHERE snapshot=?", (key,)).fetchone()
    if existing:
        return {**report_view(existing, origin), "created": False}
    report_id, filename = META[key]
    binary = make_doc(data, model, report_id)
    file = output / filename
    tmp = file.with_suffix(".part")
    tmp.write_bytes(binary)
    tmp.replace(file)
    db.execute(
        "INSERT INTO reports VALUES(?,?,?,?,?,?,?)",
        (
            key,
            report_id,
            filename,
            "FORMAL" if data["evidence_ready"] else "PRELIMINARY",
            hashlib.sha256(binary).hexdigest(),
            json.dumps(model, ensure_ascii=False),
            now(),
        ),
    )
    event(db, key, "REPORT_CREATED", "云端 Word 工具")
    return {**report_view(get_report(db, key), origin), "created": True}


def oa(db, key, origin):
    report = report_view(get_report(db, key), origin)
    rows = [
        dict(r)
        for r in db.execute(
            "SELECT role,status,read_at FROM reads WHERE snapshot=? ORDER BY rowid",
            (key,),
        )
    ]
    count = sum(r["status"] == "READ" for r in rows)
    notice = db.execute(
        "SELECT notice_id,sent_at FROM notices WHERE snapshot=?", (key,)
    ).fetchone()
    return {
        **report,
        "notice_id": notice["notice_id"] if notice else None,
        "sent_at": notice["sent_at"] if notice else None,
        "status": (
            "ALL_READ"
            if rows and count == len(rows)
            else "DELIVERED" if rows else "NOT_SENT"
        ),
        "all_read": bool(rows and count == len(rows)),
        "read_count": count,
        "recipient_count": len(rows),
        "recipients": rows,
    }


def route(db, endpoint, params, origin, output, controls, auth):
    key = key_from(params)
    if endpoint == "/analysis/evidence":
        return evidence(key)
    if endpoint == "/reports/word":
        return word(db, key, params, origin, output)
    if endpoint == "/oa/distribute":
        view = oa(db, key, origin)
        if not view["notice_id"]:
            db.execute(
                "INSERT INTO notices VALUES (?,?,?)",
                (key, META[key][0].replace("RPT", "OA"), now()),
            )
            for role in ROLES:
                db.execute(
                    "INSERT INTO reads VALUES (?,?,?,NULL)", (key, role, "UNREAD")
                )
            event(db, key, "OA_DISTRIBUTED", "云端报告分送")
        return oa(db, key, origin)
    if endpoint == "/oa/status":
        return oa(db, key, origin)
    if endpoint == "/oa/read":
        role = params.get("role")
        if role not in ROLES or not hmac.compare_digest(
            auth, "Bearer " + controls[role]
        ):
            raise Problem(401, "reader_identity_required")
        view = oa(db, key, origin)
        if not view["notice_id"]:
            raise Problem(409, "notice_not_sent")
        cur = db.execute(
            "UPDATE reads SET status='READ',read_at=? WHERE snapshot=? AND role=? AND status='UNREAD'",
            (now(), key, role),
        )
        if cur.rowcount:
            event(db, key, "OA_READ", role)
        return oa(db, key, origin)
    raise Problem(404, "route_not_found")


def create_server(host, port, data_dir, report_origin=None):
    output = data_dir / "reports"
    output.mkdir(parents=True, exist_ok=True)
    dbpath = data_dir / "return-analysis.sqlite3"
    controls_path = data_dir / "oa-readers.json"
    try:
        with open(
            controls_path,
            "x",
            encoding="utf-8",
            opener=lambda path, flags: os.open(path, flags, 0o600),
        ) as fp:
            json.dump({role: secrets.token_urlsafe(32) for role in ROLES}, fp)
    except FileExistsError:
        pass
    controls = json.loads(controls_path.read_text(encoding="utf-8"))
    with closing(sqlite3.connect(dbpath)) as db:
        db.executescript(
            """CREATE TABLE IF NOT EXISTS reports(snapshot TEXT PRIMARY KEY,report_id TEXT UNIQUE,filename TEXT,kind TEXT,sha256 TEXT,summary TEXT,generated_at TEXT);
        CREATE TABLE IF NOT EXISTS notices(snapshot TEXT PRIMARY KEY,notice_id TEXT UNIQUE,sent_at TEXT);
        CREATE TABLE IF NOT EXISTS reads(snapshot TEXT,role TEXT,status TEXT,read_at TEXT,PRIMARY KEY(snapshot,role));
        CREATE TABLE IF NOT EXISTS events(snapshot TEXT,event TEXT,actor TEXT,at TEXT);"""
        )

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body, mime="application/json; charset=utf-8"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        @property
        def report_origin(self):
            return report_origin or f"http://127.0.0.1:{self.server.server_port}"

        def do_POST(self):
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 100_000:
                    raise Problem(400, "bad_length")
                params = json.loads(self.rfile.read(size))
                with closing(sqlite3.connect(dbpath)) as db, db:
                    db.row_factory = sqlite3.Row
                    db.execute("BEGIN IMMEDIATE")
                    result = route(
                        db,
                        urlsplit(self.path).path,
                        params,
                        self.report_origin,
                        output,
                        controls,
                        self.headers.get("Authorization", ""),
                    )
                self.reply(200, result)
            except Problem as ex:
                self.reply(ex.status, {"error": ex.code})
            except (ValueError, UnicodeError):
                self.reply(400, {"error": "invalid_json"})

        def do_GET(self):
            path = urlsplit(self.path).path
            with closing(sqlite3.connect(dbpath)) as db:
                db.row_factory = sqlite3.Row
                if path == "/healthz":
                    return self.reply(200, {"status": "ok"})
                if path == "/dashboard":
                    cases = []
                    for key in META:
                        try:
                            state = oa(db, key, self.report_origin)
                        except Problem:
                            state = None
                        cases.append(
                            {
                                "snapshot": key,
                                "as_of": SOURCE["snapshots"][key]["as_of"],
                                "report": state,
                                "events": [
                                    dict(x)
                                    for x in db.execute(
                                        "SELECT event,actor,at FROM events WHERE snapshot=? ORDER BY rowid",
                                        (key,),
                                    )
                                ],
                            }
                        )
                    return self.reply(200, {"cases": cases})
                for key, (rid, name) in META.items():
                    if path == "/reports/" + rid + ".docx":
                        if not db.execute(
                            "SELECT 1 FROM reports WHERE snapshot=?", (key,)
                        ).fetchone():
                            break
                        return self.reply(
                            200,
                            (output / name).read_bytes(),
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        )
            self.reply(404, {"error": "not_found"})

    return ThreadingHTTPServer((host, port), Handler)
