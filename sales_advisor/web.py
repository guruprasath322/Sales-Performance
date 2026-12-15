"""Local web interface for the same sales agent used by the CLI."""
import argparse
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated
from zipfile import BadZipFile

import uvicorn
from fastapi import FastAPI, HTTPException, Path as PathParam
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, ConfigDict, Field
from pypdf.errors import PyPdfError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .__main__ import DEFAULT_DATA, DEFAULT_DB, value_text
from .agent import Agent, StaleReview
from .metrics import detail, summarize_group
from .sources import Playbook, SalesData, playbook_path, previous_month
from .store import Store

STATIC = Path(__file__).with_name("static")
ReviewId = Annotated[str, PathParam(pattern=r"^[a-f0-9]{32}$")]


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    text: str = Field(min_length=1, max_length=2000)
    revision: int = Field(ge=0)
    dashboard_control: bool = False


def period_summary(data, scope, month):
    period = {**scope, "month": month, "comparison": previous_month(month) if month != "0001-01" else None}
    rows = [detail(row) for row in data.lookup(period)]
    return summarize_group(rows)


def dashboard_figures(data, analysis, months):
    if not analysis:
        return {}
    scope = analysis["scope"]
    total = summarize_group(analysis["items"])
    history = []
    selected = scope["month"]
    month = selected
    while month >= months[-1] and len(history) < 6:
        record = total if month == selected else period_summary(data, scope, month)
        history.append({"month": month, **(record or {})})
        if month == months[-1]:
            break
        month = previous_month(month)
    history.reverse()
    return {"total": total, "comparison": period_summary(data, scope, scope["comparison"]), "history": history}


def chat_reply(response):
    """Keep previous answers tied to the figures and scope at the time of the turn."""
    if response["type"] == "plans":
        return f'{len(response["plans"])} saved. Open Action plans to review them.'
    if response["type"] != "analysis":
        return response.get("message", "")
    scope = response["scope"]
    total = summarize_group(response["items"])
    if not total:
        return response["message"]
    region = "All regions" if scope["region"] == "all" else scope["region"]
    product = "All products" if scope["product"] == "all" else scope["product"]
    revenue = total["values"]["revenue"]
    lines = [
        f'{region} / {product} · {scope["month"]} vs {scope["comparison"]}',
        f'Revenue {revenue:,}' if revenue is not None else 'Revenue unavailable',
        f'Target achievement {value_text(total["target_achievement"])} · Growth {value_text(total["growth"])}',
        f'Gross margin {value_text(total["gross_margin"])} · Returns {value_text(total["return_rate"])}',
    ]
    if response["recommendations"]:
        first = response["recommendations"][0]
        lines.append(f'{first["region"]} / {first["product"]} · {first["issue"].capitalize()} '
                     f'({value_text(first["value"])}). {first["action"]} [{first["source"]}]')
    else:
        lines.append(response["message"])
    if campaigns := response.get("campaigns"):
        lines.append(campaigns["gap"] or f'{len(campaigns["rows"])} matched campaign comparisons.')
    if response.get("note"):
        lines.append(response["note"])
    return "\n".join(lines)


def conversation(store, thread):
    messages = []
    question = None
    for role, content in store.recent_messages(thread):
        if role == "user":
            question = content
        elif question and not content.get("dashboard_control"):
            source = content["guidance"].get("source") if content["type"] == "policy" else None
            messages.append({"question": question, "reply": chat_reply(content), "source": source})
    return messages


def create_app(data_dir=DEFAULT_DATA, database=DEFAULT_DB):
    data = SalesData(data_dir)
    if not data.keys:
        raise ValueError("The sales and target files contain no records.")
    policy = playbook_path(data_dir)
    book = Playbook(policy)
    months = sorted({key[2] for key in data.keys}, reverse=True)
    product = "Tab-X" if "Tab-X" in data.products else "all"
    comparison = months[1] if len(months) > 1 else previous_month(months[0])
    initial = f'Review region="all" product="{product}" month={months[0]} comparison={comparison}'
    database.parent.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="Sales Advisor", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.middleware("http")
    async def headers(request, call_next):
        if request.method == "POST":
            origin = request.headers.get("origin")
            if origin and origin != str(request.base_url).rstrip("/"):
                return JSONResponse({"detail": "Open the dashboard from the local server."}, status_code=403)
        response = await call_next(request)
        response.headers.update({
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                       "img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        })
        return response

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/playbook")
    def playbook():
        if policy.suffix.casefold() == ".docx":
            return FileResponse(policy, filename=policy.name)
        return FileResponse(policy, media_type="application/pdf")

    @app.post("/api/reviews/{review_id}/open")
    def open_review(review_id: ReviewId):
        return update(review_id)

    @app.post("/api/reviews/{review_id}/message")
    def message(review_id: ReviewId, body: Message):
        return update(review_id, body)

    def update(review_id, body=None):
        with closing(Store(database)) as store:
            # Old bookmarks use this database prefix. Never accept a CLI thread name over HTTP.
            legacy = f"streamlit-{review_id}"
            thread = legacy if store.revision(legacy) else f"web-{review_id}"
            agent = Agent(data, book, store)
            result = None
            try:
                if body:
                    result = agent.turn(thread, body.text, expected_revision=body.revision,
                                        dashboard_control=body.dashboard_control)
                else:
                    revision = store.revision(thread)
                    if not revision:
                        agent.turn(thread, initial, expected_revision=0, dashboard_control=True)
                    elif saved := store.state(thread)["analysis"]:
                        # Reopen against current inputs after a restart or playbook replacement.
                        fresh = agent.analyze(saved["scope"])
                        if any(fresh.get(key) != saved.get(key) for key in ("items", "guidance", "campaigns")):
                            filters = " ".join(f'{key}="{value}"' for key, value in saved["scope"].items())
                            agent.turn(thread, f"Review {filters}", expected_revision=revision, dashboard_control=True)
            except StaleReview:
                if body:
                    raise HTTPException(409, "This review changed in another tab. Check the refreshed figures and try again.")
            with store.transaction():
                state = store.state(thread)
                analysis = state["analysis"]
                scope = state["scope"]
                payload = {
                    "options": {"regions": data.regions, "products": data.products, "channels": data.channels,
                                "months": months, "demo": book.demo, "playbook": policy.suffix[1:].upper()},
                    "scope": scope, "analysis": analysis, "revision": store.revision(thread),
                    "draft": state["draft"]["proposal"] if state.get("draft") else None,
                    "plans": store.plans_for(thread), "conversation": conversation(store, thread),
                    "response": {"type": result["type"], "message": result.get("message")} if result else None,
                    "policy": {topic: book.retrieve(topic, scope.get("product"), scope.get("channel"))
                               for topic in ("definitions", "evidence", "high returns", "low margin",
                                             "low revenue", "discount", "campaign", "exceptions")},
                }
            return {**payload, **dashboard_figures(data, analysis, months)}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def main():
    parser = argparse.ArgumentParser(description="Run the local Sales Advisor dashboard")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--database", type=Path, default=os.environ.get("SALES_ADVISOR_DATABASE", DEFAULT_DB))
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port from 1 through 65535.")
    try:
        app = create_app(args.data_dir, args.database)
        uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
    except (OSError, ValueError, BadZipFile, PyPdfError, InvalidFileException, sqlite3.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
