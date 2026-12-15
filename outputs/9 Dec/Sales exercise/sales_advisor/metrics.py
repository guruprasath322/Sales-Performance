from collections import defaultdict


def percent(numerator, denominator):
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator * 100 / denominator


def calculate_target_achievement(revenue, target):
    return percent(revenue, target)


def calculate_sales_growth(revenue, prior_revenue):
    if revenue is None or prior_revenue is None:
        return None
    return percent(revenue - prior_revenue, prior_revenue)


def calculate_product_margin(revenue, product_cost):
    if revenue is None or product_cost is None:
        return None
    return percent(revenue - product_cost, revenue)


def detail(row):
    facts, sources, gaps = {}, {}, []
    for name in ("sales", "prior", "target", "cost"):
        record, problem = row[name]
        facts[name] = record["values"] if record else {}
        sources[name] = record["sources"] if record else []
        if problem:
            gaps.append(problem)
    revenue = facts["sales"].get("revenue")
    units = facts["sales"].get("units")
    returns = facts["sales"].get("returns")
    prior = facts["prior"].get("revenue")
    target = facts["target"].get("target_revenue")
    cost = facts["cost"].get("unit_cost")
    if facts["cost"] and cost is None:
        gaps.append(f"Unit cost is blank for {row['product']}.")
    values = {
        "revenue": revenue, "prior_revenue": prior, "target_revenue": target,
        "units": units, "returns": returns,
        "product_cost": units * cost if units is not None and cost is not None else None,
    }
    item = summarize(values)
    item["gaps"].extend(gaps)
    return {**item, "region": row["region"], "product": row["product"], "sources": sources, "unit_cost": cost}


def summarize(values):
    revenue, prior, target, units, returns, cost = (
        values[name] for name in ("revenue", "prior_revenue", "target_revenue", "units", "returns", "product_cost")
    )
    conditions = [
        (target == 0, "Target achievement is unavailable because the target is zero."),
        (prior == 0, "Growth is undefined because comparison sales are zero."),
        (revenue == 0, "Gross margin is unavailable because revenue is zero."),
        (units == 0, "Return rate is unavailable because units sold are zero."),
    ]
    return {
        "values": values,
        "target_achievement": calculate_target_achievement(revenue, target),
        "growth": calculate_sales_growth(revenue, prior),
        "gross_margin": calculate_product_margin(revenue, cost),
        "return_rate": percent(returns, units),
        "gaps": [message for applies, message in conditions if applies],
    }


def summarize_group(items):
    if not items:
        return None
    values = [item["values"] for item in items]
    totals = {
        name: None if any(row[name] is None for row in values) else sum(row[name] for row in values)
        for name in values[0]
    }
    result = summarize(totals)
    result["gaps"].extend(f"{name.replace('_', ' ').capitalize()} is incomplete across the selection."
                          for name, value in totals.items() if value is None)
    return result


def summarize_regions(items):
    groups = defaultdict(list)
    for item in items:
        groups[item["region"]].append(item)
    return [{"region": region, "product_count": len(group), **summarize_group(group)}
            for region, group in sorted(groups.items())]


ROUTES = (
    ("high returns", "return_rate", "above", "Review return reasons and ask for a product quality check."),
    ("low margin", "gross_margin", "below", "Check unit costs and review pricing with the sales reviewer."),
    ("low revenue", "target_achievement", "below", "Check demand and review any matching campaign records."),
)


def identify_underperformers(item, playbook, channel):
    recommendations, checks = [], {}
    for issue, metric, direction, action in ROUTES:
        value = item[metric]
        guidance = playbook.retrieve(issue, item["product"], channel)
        limit = guidance.get("limit")
        if value is None or limit is None:
            status = "unresolved"
        elif (value > limit if direction == "above" else value < limit):
            status = "flagged"
            recommendations.append({
                "issue": issue, "region": item["region"], "product": item["product"],
                "metric": metric, "value": value, "limit": limit, "action": action,
                "source": guidance["source"], "evidence": item["sources"],
                "supporting_values": item["values"],
            })
        else:
            status = "clear"
        checks[issue] = {"status": status, "guidance": guidance}
    return recommendations, checks
