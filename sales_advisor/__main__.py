import argparse
import json
import sqlite3
import sys
from pathlib import Path
from zipfile import BadZipFile

from openpyxl.utils.exceptions import InvalidFileException
from pypdf.errors import PyPdfError

from .agent import Agent, HELP
from .sources import Playbook, SalesData
from .store import Store


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "outputs" / "01a255c5-314e-7da3-a676-903c414e9e61"
DEFAULT_DB = ROOT / ".sales-advisor" / "history.sqlite3"
METRICS = {"target_achievement": "Target reached", "growth": "Sales growth",
           "gross_margin": "Gross margin", "return_rate": "Return rate"}


def value_text(value):
    return f"{value:.2f}%" if value is not None else "unavailable"


def metrics_text(item):
    return " | ".join(f"{label} {value_text(item[key])}" for key, label in METRICS.items())


def analysis_lines(response):
    scope = response["scope"]
    yield f"{scope['region']} / {scope['product']}, {scope['month']} compared with {scope['comparison']}"
    for item in response["items"]:
        yield f"- {item['region']} / {item['product']}: {metrics_text(item)}"
        for gap in item["gaps"]:
            yield f"  {gap}"
        for issue, check in item["checks"].items():
            if not check["guidance"]["source"]:
                yield f"  No verified playbook rule for {issue}."
        sources = [ref for refs in item["sources"].values() for ref in refs]
        if sources:
            yield f"  Data: {', '.join(sources)}"
    for summary in response["regional_summary"]:
        if summary["product_count"] > 1:
            yield f"- {summary['region']} total: {metrics_text(summary)}"
            for gap in summary["gaps"]:
                yield f"  {gap}"
    for number, record in enumerate(response["recommendations"], 1):
        yield f"{number}. {record['region']} / {record['product']} — {record['issue']} ({value_text(record['value'])})"
        yield f"   {record['action']} [{record['source']}]"
    campaigns = response.get("campaigns")
    if campaigns:
        if campaigns["gap"]:
            yield campaigns["gap"]
        yield from campaigns.get("coverage", [])
        for entry in campaigns["rows"]:
            yield f"- {entry['region']} / {entry['product']} / {entry['channel']}"
            for month, record in entry["periods"].items():
                yield f"  {month}: {record['campaign_units']:,} units, {record['campaign_revenue']:,} revenue"
                yield f"  Data: {', '.join(record['sources'])}"
        if campaigns["guidance"]["source"]:
            yield f"Campaign guidance: {campaigns['guidance']['source']}"
    if response.get("note"):
        yield response["note"]


def plan_lines(plan):
    if "id" in plan:
        yield f"Plan {plan['id']} · recorded {plan['created_at']}"
    yield f"{plan['region']} / {plan['product']}, {plan['month']} compared with {plan['comparison']}"
    yield f"{plan['issue'].capitalize()} ({value_text(plan['value'])}). {plan['action']}"
    yield f"Owner: {plan['owner']} | Review date: {plan['review_date']}"
    yield f"Guidance: {plan['source']}"


def show(response, as_json):
    if as_json:
        print(json.dumps(response, ensure_ascii=False, indent=2))
        return
    if response.get("demo_policy") and response["type"] in ("analysis", "discount", "policy"):
        print("Source: fictional demo playbook.")
    if response.get("message"):
        print(response["message"])
    if response["type"] == "analysis":
        print("\n".join(analysis_lines(response)))
    if response["type"] == "discount" and response.get("analysis"):
        print("\n".join(analysis_lines(response["analysis"])))
    if response["type"] == "policy" and response["guidance"]["source"]:
        print(response["guidance"]["source"])
    if "plan" in response:
        print("\n".join(plan_lines(response["plan"])))
    if "plans" in response:
        if response["plans"]:
            print("\n\n".join("\n".join(plan_lines(plan)) for plan in response["plans"]))
        else:
            print("No reviewed plans have been saved in this chat.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sales Performance Advisory Agent")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA, help="folder that holds the five input files")
    parser.add_argument("--database", type=Path, default=DEFAULT_DB, help="path for the local history and plans")
    parser.add_argument("--thread", default="demo", help="name of the chat to start or resume")
    parser.add_argument("--ask", help="send a single message and exit")
    parser.add_argument("--json", action="store_true", help="show the structured response as JSON")
    args = parser.parse_args(argv)
    if not args.thread.strip() or len(args.thread) > 80:
        parser.error("Choose a chat name between 1 and 80 characters.")
    store = None
    try:
        data = SalesData(args.data_dir)
        playbook = Playbook(args.data_dir / "Fictional_Sales_Playbook.pdf")
        args.database.parent.mkdir(parents=True, exist_ok=True)
        store = Store(args.database)
        agent = Agent(data, playbook, store)
        if args.ask is not None:
            show(agent.turn(args.thread, args.ask), args.json)
            return 0
        print(f"Sales Performance Advisory Agent | Chat: {args.thread}")
        print(HELP)
        print(f"Regions: {', '.join(data.regions)}. Products: {', '.join(data.products)}.")
        print("Type 'exit' to close. Saved chats and reviewed plans stay in the local database.")
        while True:
            try:
                message = input("\nYou > ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if message.strip().casefold() in ("exit", "quit"):
                break
            show(agent.turn(args.thread, message), args.json)
    except (OSError, ValueError, BadZipFile, PyPdfError, InvalidFileException, sqlite3.Error) as error:
        print(f"Could not run the agent: {error}", file=sys.stderr)
        return 1
    finally:
        if store is not None:
            store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
