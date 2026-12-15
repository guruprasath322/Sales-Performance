import calendar
import math
import re
from datetime import date

from .metrics import detail, identify_underperformers, summarize_regions
from .sources import checked_month, previous_month


MONTH_NAMES = {
    name.casefold(): month
    for names in (calendar.month_name, calendar.month_abbr)
    for month, name in enumerate(names) if name
}
PERIOD = re.compile(r"\b\d{4}-\d{2}\b|\b(" + "|".join(MONTH_NAMES) + r")\s+(\d{4})\b", re.I)
FIELD = re.compile(r'\b(month|comparison|region|product|channel)\s*=\s*(?:"([^"]+)"|([^\s,]+))', re.I)
FOLLOWUP = re.compile(r"\b(?:last|previous|prior) month\b", re.I)
DISCOUNT = re.compile(r"\b(discount|offer|off|markdown)\b", re.I)
PERCENT = re.compile(r"(?<![\w.,])([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(?:%|percent\b)", re.I)
REQUIRED = {"month": "review month", "comparison": "comparison month", "region": "region", "product": "product"}
HELP = (
    "Try: Review South Tab-X for 2026-09 versus 2026-08. "
    "Then ask: What about last month? "
    "Use all regions or all products for a wider review. "
    "For campaigns, include a channel such as Email or Online store. "
    "Use 'save 1 | owner | YYYY-MM-DD' to prepare a plan, 'confirm save' to record it, "
    "or 'plans' to list recorded plans."
)


def contains(text, term):
    return re.search(rf"(?<![\w-]){re.escape(term)}(?![\w-])", text, re.I) is not None


class StaleReview(Exception):
    """A different client has changed the recommendations or draft."""


class Agent:
    def __init__(self, data, playbook, store):
        self.data, self.playbook, self.store = data, playbook, store

    def turn(self, thread, message, *, expected_revision=None, dashboard_control=False):
        message = message.strip()
        if not message or len(message) > 2000:
            return {"type": "question", "message": "Enter a request of 1 to 2,000 characters."}
        with self.store.transaction():
            if expected_revision is not None and expected_revision != self.store.revision(thread):
                raise StaleReview
            state = self.store.state(thread)
            try:
                result = self.respond(thread, state, message)
            except ValueError as error:
                result = {"type": "question", "message": str(error)}
            result["demo_policy"] = self.playbook.demo
            recorded = {**result, "dashboard_control": True} if dashboard_control else result
            self.store.record_turn(thread, state, message, recorded)
            return result

    def respond(self, thread, state, message):
        lower = message.casefold()
        if lower in ("help", "/help"):
            return {"type": "help", "message": HELP}
        if lower == "plans":
            return {"type": "plans", "plans": self.store.plans_for(thread)}
        if lower.startswith("policy "):
            topic = lower.removeprefix("policy ").strip()
            topic = {"discounts": "discount", "campaigns": "campaign"}.get(topic, topic)
            scope = state["scope"]
            guidance = self.playbook.retrieve(topic, scope.get("product"), scope.get("channel"))
            return {"type": "policy", "guidance": guidance,
                    "message": guidance.get("text", "No matching policy section was verified.")}
        if lower == "cancel":
            state.update(draft=None, pending=None)
            return {"type": "cancelled", "message": "Pending request cancelled."}
        if lower == "confirm save":
            return self.confirm_plan(thread, state)
        if lower == "save" or lower.startswith("save "):
            return self.prepare_plan(state, message)

        fresh_review = re.match(r"^(review|analyse|analyze)\b", lower) and not FOLLOWUP.search(message)
        scope, changed = self.resolve_scope(message, {} if fresh_review else state["scope"])
        pending = {} if fresh_review else state.get("pending") or {}
        mode = pending.get("mode", "review")
        if re.match(r"^(review|analyse|analyze)\b", lower):
            mode = "review"
        if re.search(r"\bcampaigns?\b", lower) or (mode == "review" and scope.get("channel")):
            mode = "campaign"
        requested_discount = DISCOUNT.search(message)
        if requested_discount:
            mode = "discount"
        if re.search(r"\b(why|cause|caused|because|prove|proves)\b", lower):
            # Causation requests cannot change the calculation or add a claim.
            note = "These records can show changes or patterns. They do not establish what caused them."
        else:
            note = pending.get("note")

        amount = None
        if mode == "discount":
            amounts = PERCENT.findall(message.replace("−", "-"))
            if len(amounts) > 1:
                state["pending"] = {"mode": "discount", "note": note}
                return {"type": "question", "message": "Give one discount percentage at a time."}
            if amounts:
                amount = float(amounts[0])
            elif not requested_discount:
                amount = pending.get("amount")
            if amount is not None and (not math.isfinite(amount) or amount < 0):
                state["pending"] = None
                return {"type": "discount", "status": "declined",
                        "message": "Enter a discount from 0% to 100%."}

        if not (changed or FOLLOWUP.search(message) or pending or re.search(
            r"\b(review|analyse|analyze|sales|targets?|margin|returns?|growth|campaigns?|why)\b", lower
        ) or mode == "discount"):
            return {"type": "help", "message": HELP}

        if scope != state["scope"] or fresh_review:
            # A draft carries its own scope and is rechecked on confirmation.
            state["analysis"] = None
        state["scope"] = scope
        state["pending"] = {"mode": mode, "amount": amount, "note": note}
        if mode == "discount":
            immediate = self.check_discount_amount(scope, amount)
            if immediate:
                if immediate["type"] != "question":
                    state["pending"] = None
                return immediate
        missing = [label for key, label in REQUIRED.items() if key not in scope]
        if mode == "campaign" and not scope.get("channel"):
            missing.append("campaign channel")
        if missing:
            return {"type": "question", "scope": scope, "missing": missing,
                    "message": "Please provide " + ", ".join(missing) + "."}
        if scope["month"] == scope["comparison"]:
            return {"type": "question", "message": "Choose a different comparison month."}
        if scope["comparison"] > scope["month"]:
            return {"type": "question", "message": "Choose a comparison month before the review month."}
        analysis = self.analyze(scope)
        state.update(analysis=analysis, pending=None)
        if note:
            analysis["note"] = note
        if mode == "discount":
            return self.discount_result(analysis, amount)
        return analysis

    def resolve_scope(self, message, current):
        scope = current.copy()
        explicit = {}
        for match in FIELD.finditer(message):
            name = match[1].casefold()
            if name in explicit:
                raise ValueError(f"Give one value for {name}.")
            explicit[name] = match[2] or match[3]
        free_text = FIELD.sub("", message)
        periods = [f"{m[2]}-{MONTH_NAMES[m[1].casefold()]:02d}" if m[1] else m[0]
                   for m in PERIOD.finditer(free_text)]
        if len(periods) > 2:
            raise ValueError("Give one review month and one comparison month.")
        relative = FOLLOWUP.search(free_text)
        if relative and not periods and "month" not in explicit:
            if "month" not in scope:
                raise ValueError("Give a review month before asking about the previous month.")
            month = previous_month(scope["month"])
            previous_comparison = scope.get("comparison", month)
            scope.update(month=month, comparison=previous_month(previous_comparison))
        elif periods:
            if len(periods) == 1 and (re.search(r"\b(comparison|compare to|compare with|versus|vs\.?)\b", free_text, re.I)
                                      or ("month" in scope and "comparison" not in scope and not relative)):
                explicit.setdefault("comparison", periods[0])
            else:
                explicit.setdefault("month", periods[0])
                if len(periods) == 2:
                    explicit.setdefault("comparison", periods[1])
        for key in ("month", "comparison"):
            if key in explicit:
                try:
                    value = checked_month(explicit[key])
                except ValueError as error:
                    raise ValueError(f"Use a valid YYYY-MM value for {key}.") from error
                if key == "month" and value != scope.get(key) and "comparison" not in explicit:
                    scope.pop("comparison", None)
                scope[key] = value
        for name, values in (("region", self.data.regions), ("product", self.data.products),
                             ("channel", self.data.channels)):
            selected = [value for value in values if contains(free_text, value)]
            all_selected = name != "channel" and contains(free_text, f"all {name}s")
            if name in explicit:
                selected = [value for value in values if value.casefold() == explicit[name].casefold()]
                all_selected = name != "channel" and explicit[name].casefold() == "all"
                if not selected and not all_selected:
                    if name == "channel" and explicit[name].casefold() == "none":
                        scope.pop(name, None)
                        continue
                    raise ValueError(f"Choose a known {name}: {', '.join(values)}" + (", or all." if name != "channel" else "."))
            if len(selected) > 1 or (selected and all_selected):
                raise ValueError(f"Choose one {name}" + (" or use all." if name != "channel" else "."))
            if selected or all_selected:
                scope[name] = selected[0] if selected else "all"
        return scope, scope != current or bool(explicit or periods)

    def analyze(self, scope):
        items = [detail(row) for row in self.data.lookup(scope)]
        recommendations = []
        for item in items:
            suggested, item["checks"] = identify_underperformers(item, self.playbook, scope.get("channel"))
            recommendations.extend(suggested)
        priority = {"high returns": 0, "low margin": 1, "low revenue": 2}
        recommendations.sort(key=lambda entry: priority[entry["issue"]])
        open_checks = any(check["status"] == "unresolved" for item in items for check in item["checks"].values())
        if not items:
            message = "No sales records match this request. Ask the reviewer to check the dates and sources."
        elif not recommendations and open_checks:
            message = "There is not enough evidence to suggest an action. Ask the reviewer to check the gaps below."
        elif not recommendations:
            message = "No improvement action fits the checks for this scope. A reviewer can confirm the result."
        elif open_checks:
            message = "These suggestions are based on the available evidence. Resolve the open checks with the reviewer."
        else:
            message = "Review the suggested actions. A person makes the final decision."
        guidance = {
            topic: self.playbook.retrieve(topic, scope["product"], scope.get("channel"))
            for topic in ("definitions", "evidence", "campaign", "exceptions")
        }
        analysis = {
            "type": "analysis", "message": message, "scope": scope, "items": items, "guidance": guidance,
            "regional_summary": summarize_regions(items), "recommendations": recommendations,
        }
        if scope.get("channel"):
            rule = guidance["campaign"]
            campaign = (self.data.lookup_campaigns(scope) if rule["source"]
                        else {"rows": [], "gap": "No matching campaign guidance was verified."})
            analysis["campaigns"] = {**campaign, "guidance": rule}
            analysis["note"] = "Campaign figures are already part of sales. They do not establish what caused a change."
        return analysis

    def check_discount_amount(self, scope, amount):
        if amount is None:
            return {"type": "question", "message": "What discount percentage should I check?"}
        rule = self.playbook.retrieve("discount", scope.get("product"), scope.get("channel"))
        if rule.get("limit") is not None and amount > rule["limit"]:
            return {"type": "discount", "status": "declined", "amount": amount, "guidance": rule,
                    "message": f"Declined. The playbook limits discounts to {rule['limit']:g}%. See {rule['source']}."}
        if amount > 100:
            return {"type": "discount", "status": "declined", "message": "Enter a discount from 0% to 100%."}
        return None

    def discount_result(self, analysis, amount):
        scope, items = analysis["scope"], analysis["items"]
        rule = self.playbook.retrieve("discount", scope["product"], scope.get("channel"))
        result = {"type": "discount", "amount": amount, "guidance": rule, "scope": scope, "analysis": analysis}
        if rule.get("limit") is None:
            return {**result, "status": "withheld", "message": "No matching discount cap could be verified."}
        if len(items) != 1 or "all" in (scope["region"], scope["product"]):
            return {**result, "status": "withheld",
                    "message": "Choose one region and product with matching sales before checking a discount."}
        checks = items[0]["checks"]
        if checks["low revenue"]["status"] != "flagged" or any(
            checks[issue]["status"] != "clear" for issue in ("low margin", "high returns")
        ):
            return {**result, "status": "withheld", "message": (
                "The playbook requires a supported sales shortfall and clear margin and return checks. "
                f"See {rule['source']}."
            )}
        return {**result, "status": "human_review", "message": (
            f"The requested rate is within the {rule['limit']:g}% cap and may go to a person for review. "
            f"See {rule['source']}."
        )}

    def prepare_plan(self, state, message):
        fields = [field.strip() for field in message[4:].split("|")]
        if len(fields) != 3 or not fields[0].isdigit() or not 0 < len(fields[1]) <= 120:
            raise ValueError("Use 'save 1 | owner | YYYY-MM-DD' with a recommendation number and the plan owner's name.")
        index, owner, review_date = fields
        try:
            if date.fromisoformat(review_date).isoformat() != review_date:
                raise ValueError
        except ValueError as error:
            raise ValueError("Enter a valid review date in YYYY-MM-DD format.") from error
        analysis = state.get("analysis")
        recommendations = analysis["recommendations"] if analysis else []
        number = int(index)
        if not 1 <= number <= len(recommendations):
            raise ValueError("Run a review and choose one of its numbered recommendations.")
        selected = recommendations[number - 1]
        scope = analysis["scope"]
        current = self.analyze(scope)["recommendations"]
        if selected not in current:
            raise ValueError("The supporting results changed. Run the review again before saving.")
        proposal = {**selected, "month": scope["month"], "comparison": scope["comparison"],
                    "channel": scope.get("channel"), "owner": " ".join(owner.split()), "review_date": review_date}
        state["draft"] = {"proposal": proposal, "scope": scope, "recommendation": selected}
        return {"type": "draft", "plan": proposal, "message": "Review this draft. Enter 'confirm save' to record it."}

    def confirm_plan(self, thread, state):
        draft = state.get("draft")
        if not draft:
            raise ValueError("There is no draft to save. Choose a recommendation and prepare a plan first.")
        if draft["recommendation"] not in self.analyze(draft["scope"])["recommendations"]:
            state["draft"] = None
            raise ValueError("The supporting results changed. Run the review again before saving.")
        plan = self.store.save_sales_action_plan(thread, draft["proposal"])
        state["draft"] = None
        message = "Reviewed plan saved." if plan["created"] else "This plan was already saved."
        return {"type": "saved", "message": message, "plan": plan}
