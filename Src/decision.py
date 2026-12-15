"""Read-only training exercise. Run 'python decision.py' for the South / Tab-X example."""
import csv
import json
import math
import re
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from openpyxl.utils.exceptions import InvalidFileException
from pypdf.errors import PyPdfError

from sales_advisor.agent import Agent
from sales_advisor.metrics import ROUTES, summarize_group
from sales_advisor.sources import SalesData, Playbook, checked_month, playbook_path, previous_month

DATA = Path(__file__).resolve().parents[1] / "KnowledgeSource"
FILE_ERRORS = (OSError, ValueError, csv.Error, ParseError, BadZipFile, InvalidFileException,
               PyPdfError, KeyError, OverflowError, EOFError)
PENDING = [
    "To be confirmed: trainer approval of the decision plan and demo policy.",
    "To be confirmed: real reporting definitions, policy owner and authorized reviewers.",
    "To be confirmed: storage location and retention period for reviewed plans.",
]


def available_options(data_dir=DATA):
    """Read the available choices without selecting any of them for the user."""
    data = SalesData(Path(data_dir))
    if not data.keys:
        raise ValueError("The sales and target files contain no records.")
    return {
        "region": [*data.regions, "all"],
        "product": [*data.products, "all"],
        "month": sorted({key[2] for key in data.keys}, reverse=True),
        "channel": data.channels,
    }


def previous_request(scope):
    """Retain the selected filters and move both dates back one calendar month."""
    return {**scope, "month": previous_month(scope["month"]),
            "comparison": previous_month(scope["comparison"])}


def _empty_result():
    return {
        "status": "needs_input", "message": "", "scope": {}, "advice": [],
        "rules_applied": [], "evidence": [], "missing_information": [],
        "limitations": ["Fictional training data and draft rules. No real offer or action is authorized.",
                        "Sales patterns alone cannot establish a cause."],
        "unresolved_items": PENDING.copy(), "human_review_needed": False,
        "metrics": [], "regional_totals": [], "totals": None, "campaigns": [],
        "discount": None,
    }


def _check_inputs(data, fields, discount):
    """Return the validated scope, optional discount and all input problems."""
    scope, problems = {}, []
    for key, label in (("region", "region"), ("product", "product"),
                       ("month", "review month"), ("comparison", "comparison month"),
                       ("channel", "campaign channel")):
        raw = fields.get(key)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            if key != "channel":
                problems.append(f"Please provide the {label}.")
            continue
        if not isinstance(raw, str):
            problems.append(f"Enter a valid {label}.")
            continue
        text = raw.strip()
        if key in ("month", "comparison"):
            try:
                scope[key] = checked_month(text)
            except ValueError:
                problems.append(f"Use YYYY-MM for the {label}, for example 2026-09.")
        else:
            choices = {"region": [*data.regions, "all"], "product": [*data.products, "all"],
                       "channel": data.channels}[key]
            match = next((v for v in choices if v.casefold() == text.casefold()), None)
            if match is None:
                problems.append(f"Unknown {label}. Choose from {', '.join(choices) or 'no available entries'}.")
            else:
                scope[key] = match
    if "month" in scope and "comparison" in scope and scope["month"] <= scope["comparison"]:
        problems.append("Choose a comparison month earlier than the review month.")

    amount = None
    if discount is not None and str(discount).strip():
        text = str(discount).strip()
        if re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)\s*%?", text):
            amount = float(text.rstrip("%").strip())
        if amount is None or not math.isfinite(amount):
            problems.append("Enter one non-negative discount percentage or leave it blank.")
    return scope, amount, problems


def _explain_item(result, item):
    """Turn the agent's existing checks into a readable record with its source rows."""
    label = f"{item['region']} / {item['product']}"
    result["missing_information"].extend(f"{label} — {gap}" for gap in item["gaps"])
    result["evidence"].append({
        "record": label, "inputs": {**item["values"], "unit_cost": item["unit_cost"]},
        "references": item["sources"],
    })
    result["metrics"].append({"record": label, **{k: item[k] for k in
                              ("target_achievement", "growth", "gross_margin", "return_rate")}})
    for issue, metric, direction, _ in ROUTES:
        check = item["checks"][issue]
        rule = check["guidance"]
        limit = rule.get("limit")
        if limit is None:
            conflicts = ", ".join(rule.get("conflicting_sources", []))
            result["missing_information"].append(
                f"{label} — No verified rule for {issue}." + (f" Check {conflicts}." if conflicts else ""))
        outcome = check["status"]
        if issue == "low revenue" and outcome == "clear":
            outcome = "target met"
        result["rules_applied"].append({
            "record": label, "rule": issue, "measure": metric, "value": item[metric],
            "condition": f"{direction} {limit:g}%" if limit is not None else "Unverified",
            "result": outcome, "source": rule["source"],
        })


def _explain_options(result, agent, analysis, amount):
    """Keep campaign evidence separate. Delegate offer checks to the existing agent."""
    scope = analysis["scope"]
    if "campaigns" in analysis:
        campaign = analysis["campaigns"]
        result["campaigns"] = campaign["rows"]
        if campaign["gap"]:
            result["missing_information"].append(campaign["gap"])
        result["missing_information"].extend(campaign.get("coverage", []))
        result["limitations"].append(analysis["note"])
        result["rules_applied"].append({
            "record": scope["channel"], "rule": "Campaign coverage",
            "condition": "Same region, product and channel in both months",
            "result": f"{len(campaign['rows'])} complete comparisons",
            "source": campaign["guidance"]["source"],
        })
    if amount is not None:
        response = agent.check_discount_amount(scope, amount) or agent.discount_result(analysis, amount)
        rule = response.get("guidance", {})
        cap = rule.get("limit")
        result["discount"] = {"requested": amount, "status": response["status"],
                              "message": response["message"], "source": rule.get("source")}
        if cap is None:
            result["missing_information"].append("No verified discount limit is available.")
        result["rules_applied"].append({
            "record": f"{amount:g}% requested", "rule": "Discount review",
            "condition": (f"At most {cap:g}% with a shortfall and clear margin and return checks"
                          if cap is not None else "Unverified"),
            "result": response["status"], "source": rule.get("source"),
        })


def request_advice(region=None, product=None, month=None, comparison=None, *,
                   channel=None, discount=None, data_dir=DATA, _agent=None):
    """Return an explained training decision. This function never saves or approves anything."""
    result = _empty_result()
    try:
        data = _agent.data if _agent else SalesData(Path(data_dir))
        fields = dict(region=region, product=product, month=month, comparison=comparison, channel=channel)
        scope, amount, problems = _check_inputs(data, fields, discount)
        result["scope"] = scope
        if problems:
            result.update(message="Please correct the request before running the review.",
                          missing_information=problems)
            return result

        # These methods read data only. No database, conversation or external service is used.
        agent = _agent or Agent(data, Playbook(playbook_path(Path(data_dir))), store=None)
        analysis = agent.analyze(scope)
    except FILE_ERRORS as error:
        result.update(status="source_error", message="The project files could not be checked.",
                      missing_information=[str(error)], human_review_needed=True)
        return result

    result.update(message=analysis["message"], human_review_needed=True,
                  totals=summarize_group(analysis["items"]), regional_totals=analysis["regional_summary"])
    for item in analysis["items"]:
        _explain_item(result, item)
    for topic in ("definitions", "evidence"):
        guidance = analysis["guidance"][topic]
        if guidance["source"]:
            result["evidence"].append({"record": topic.capitalize(), "source": guidance["source"]})
        else:
            result["missing_information"].append(f"No verified playbook section for {topic}.")

    result["advice"] = analysis["recommendations"]
    _explain_options(result, agent, analysis, amount)
    if not analysis["items"]:
        result["status"] = "no_match"
        result["missing_information"].append("No matching sales or targets for the selected scope and months.")
    elif result["advice"]:
        result["status"] = "partial" if result["missing_information"] else "recommendation"
    elif any(check["result"] == "unresolved" for check in result["rules_applied"]):
        result["status"] = "insufficient_evidence"
    else:
        result["status"] = "no_action"
    return result


if __name__ == "__main__":
    example = request_advice("South", "Tab-X", "2026-09", "2026-08")
    print(json.dumps(example, ensure_ascii=False, indent=2))
