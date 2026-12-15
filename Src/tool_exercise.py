"""Standalone lookup and save tools for the sales training exercise."""
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from decision import DATA, FILE_ERRORS, _check_inputs
from sales_advisor.sources import SalesData, Playbook, playbook_path


def lookup(region, product, month, comparison, *, channel=None, data_dir=DATA):
    """Return source records and any gaps for the selected scope."""
    try:
        folder = Path(data_dir)
        data = SalesData(folder)
        scope, _, gaps = _check_inputs(
            data, dict(region=region, product=product, month=month,
                       comparison=comparison, channel=channel), None)
        if gaps:
            return {"status": "invalid", "records": [], "gaps": gaps}
        rows = data.lookup(scope)
        for row in rows:
            for field in ("sales", "prior", "target", "cost"):
                _, gap = row[field]
                if gap:
                    gaps.append(gap)
            cost, _ = row["cost"]
            if cost and cost["values"]["unit_cost"] is None:
                gaps.append(f"Unit cost is blank for {row['product']}.")
        if not rows:
            gaps.append("No sales or target records match these filters and months.")
        result = {"status": ("partial" if gaps else "found") if rows else "no_match",
                  "scope": scope, "records": rows, "gaps": gaps}
        if channel:
            result["campaigns"] = data.lookup_campaigns(scope)
        return result
    except FILE_ERRORS as error:
        return {"status": "error", "records": [], "gaps": [str(error)]}


def lookup_rule(topic, *, product=None, channel=None, data_dir=DATA):
    """Return playbook guidance and its citation, or explain why it is unavailable."""
    try:
        if not isinstance(topic, str) or not topic.strip():
            return {"source": None, "message": "Enter a playbook topic."}
        result = Playbook(playbook_path(Path(data_dir))).retrieve(topic.strip().casefold(), product, channel)
        if not result["source"]:
            result["message"] = "No verified playbook rule matches this request."
        return result
    except FILE_ERRORS as error:
        return {"source": None, "message": f"Could not read the playbook. {error}"}


def save_result(result, path="review_results.sqlite3"):
    """Record completed advice with its evidence and return an ID. Saving only records the result."""
    fields = ("scope", "status", "message", "advice", "discount", "rules_applied", "evidence",
              "missing_information", "limitations", "unresolved_items", "human_review_needed")
    try:
        if result["status"] not in {"recommendation", "partial", "no_action", "insufficient_evidence", "no_match"}:
            return {"status": "error", "message": "Finish the review before saving its result."}
        payload = json.dumps({key: result[key] for key in fields}, sort_keys=True, allow_nan=False)
        fingerprint = hashlib.sha256(payload.encode()).hexdigest()
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS results
                          (fingerprint TEXT PRIMARY KEY, id TEXT, saved_at TEXT, result TEXT)""")
            cursor = db.execute("INSERT OR IGNORE INTO results VALUES (?, ?, ?, ?)",
                                (fingerprint, str(uuid4()), stamp, payload))
            result_id, saved_at = db.execute("SELECT id, saved_at FROM results WHERE fingerprint = ?",
                                              (fingerprint,)).fetchone()
            return {"status": "saved" if cursor.rowcount else "already_saved",
                    "id": result_id, "saved_at": saved_at}
    except (OSError, sqlite3.Error, KeyError, TypeError, ValueError) as error:
        return {"status": "error", "message": f"Could not save this result. {error}"}


if __name__ == "__main__":
    from decision import request_advice
    scope = ("South", "Tab-X", "2026-09", "2026-08")
    review = request_advice(*scope)
    print(json.dumps({"matched": lookup(*scope), "no_match": lookup(*scope[:2], "2026-03", "2026-02"),
                      "guidance": lookup_rule("high returns"), "save": save_result(review),
                      "repeat": save_result(review)}, indent=2))
