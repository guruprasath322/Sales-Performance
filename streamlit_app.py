import os
import re
import sqlite3
from pathlib import Path
from uuid import uuid4

import streamlit as st

from sales_advisor.__main__ import DEFAULT_DATA, DEFAULT_DB, METRICS, value_text
from sales_advisor.agent import Agent
from sales_advisor.sources import Playbook, SalesData
from sales_advisor.store import Store


def send(agent, thread, message):
    response = agent.turn(thread, message)
    st.session_state.response = response
    if response["type"] == "analysis":
        st.session_state.analysis = response
    elif response.get("analysis"):
        st.session_state.analysis = response["analysis"]
    return response


def review_filters(agent, thread):
    data = agent.data
    months = sorted({month for _, _, month in data.keys}, reverse=True)
    with st.sidebar:
        st.header("Review filters")
        with st.form("review_filters"):
            regions = ["all", *data.regions]
            products = ["all", *data.products]
            region = st.selectbox("Region", regions, index=regions.index("South") if "South" in regions else 0,
                                  format_func=lambda value: "All regions" if value == "all" else value)
            product = st.selectbox("Product", products, index=products.index("Tab-X") if "Tab-X" in products else 0,
                                   format_func=lambda value: "All products" if value == "all" else value)
            month = st.selectbox("Review month", months)
            comparison = st.selectbox("Compare with", months, index=min(1, len(months) - 1))
            channel = st.selectbox("Campaign channel", [None, *data.channels],
                                   format_func=lambda value: value or "Sales review only")
            submitted = st.form_submit_button("Run review", type="primary", width="stretch")
        if submitted:
            request = f'Review region="{region}" product="{product}" month={month} comparison={comparison}'
            if channel:
                request += f' campaign channel="{channel}"'
            send(agent, thread, request)
        has_month = bool(agent.store.state(thread)["scope"].get("month"))
        if st.button("Previous month", disabled=not has_month, width="stretch"):
            send(agent, thread, "What about last month?")


def show_analysis(analysis, data):
    scope = analysis["scope"]
    st.caption(f"{scope['region'].title() if scope['region'] == 'all' else scope['region']} / {scope['product']} "
               f"· {scope['month']} compared with {scope['comparison']}")
    items = analysis["items"]
    if len(items) == 1:
        for column, (key, label) in zip(st.columns(4), METRICS.items()):
            column.metric(label, value_text(items[0][key]))
    elif items:
        for title, records in (("Product results", items), ("Regional totals", analysis["regional_summary"])):
            st.subheader(title)
            st.dataframe([
                {"Region": item["region"], "Product": item.get("product", "All selected products"),
                 **{label: value_text(item[key]) for key, label in METRICS.items()}}
                for item in records
            ], hide_index=True, width="stretch")
    if analysis["recommendations"]:
        st.subheader("Suggested actions")
        for number, item in enumerate(analysis["recommendations"], 1):
            st.markdown(f"**{number}. {item['issue'].capitalize()} · {item['region']} / {item['product']}**")
            st.write(item["action"])
            st.caption(item["source"])
    if items:
        with st.expander("Data sources and gaps"):
            for item in items:
                st.markdown(f"**{item['region']} / {item['product']}**")
                for gap in item["gaps"]:
                    st.write(gap)
                for issue, check in item["checks"].items():
                    if not check["guidance"]["source"]:
                        st.write(f"No verified playbook rule for {issue}.")
                for references in item["sources"].values():
                    for reference in references:
                        st.caption(reference)
    if campaigns := analysis.get("campaigns"):
        st.subheader("Campaign results")
        if "coverage" not in campaigns and campaigns["guidance"]["source"]:
            campaigns = {**data.lookup_campaigns(scope), "guidance": campaigns["guidance"]}
        if campaigns["gap"]:
            st.info(campaigns["gap"])
        if campaigns.get("coverage"):
            with st.expander("Campaign coverage details"):
                for detail in campaigns["coverage"]:
                    st.write(detail)
        rows = [
            {"Region": entry["region"], "Product": entry["product"], "Channel": entry["channel"],
             "Month": month, "Units": value["campaign_units"], "Revenue": value["campaign_revenue"]}
            for entry in campaigns["rows"] for month, value in entry["periods"].items()
        ]
        if rows:
            st.dataframe(rows, hide_index=True, width="stretch")
        if campaigns["guidance"]["source"]:
            st.caption(campaigns["guidance"]["source"])
    if analysis.get("note"):
        st.caption(analysis["note"])


def show_plan(plan):
    st.markdown(f"**{plan['issue'].capitalize()} · {plan['region']} / {plan['product']}**")
    st.write(plan["action"])
    st.text(f"Owner: {plan['owner']}   Review date: {plan['review_date']}")
    st.caption(f"{plan['month']} compared with {plan['comparison']} · {plan['source']}")
    if plan.get("id"):
        st.caption(f"Plan reference: {plan['id']}")


def action_plans(agent, thread):
    state = agent.store.state(thread)
    draft = state.get("draft")
    if draft:
        st.subheader("Review draft")
        show_plan(draft["proposal"])
        confirm, discard = st.columns(2)
        if confirm.button("Confirm and save", type="primary"):
            st.session_state.plan_feedback = send(agent, thread, "confirm save")
            st.rerun()
        if discard.button("Discard draft"):
            st.session_state.plan_feedback = send(agent, thread, "cancel")
            st.rerun()
    elif state.get("analysis") and state["analysis"]["recommendations"]:
        recommendations = state["analysis"]["recommendations"]
        with st.form("plan_form"):
            choice = st.selectbox(
                "Recommendation", range(len(recommendations)),
                format_func=lambda i: f"{recommendations[i]['issue'].capitalize()} · "
                                      f"{recommendations[i]['region']} / {recommendations[i]['product']}",
            )
            owner = st.text_input("Plan owner", max_chars=120)
            review_date = st.date_input("Review date")
            if st.form_submit_button("Prepare draft"):
                st.session_state.plan_feedback = send(agent, thread, f"save {choice + 1} | {owner} | {review_date}")
                st.rerun()
    else:
        st.info("Run a review with a suggested action to prepare a plan.")
    if feedback := st.session_state.get("plan_feedback"):
        if feedback["type"] == "saved":
            st.success(feedback["message"])
        elif feedback["type"] in ("question", "cancelled"):
            st.info(feedback["message"])
    st.subheader("Saved plans")
    plans = agent.store.plans_for(thread)
    if not plans:
        st.caption("No plans saved in this review yet.")
    for plan in plans:
        show_plan(plan)


def dashboard(agent, thread):
    review_filters(agent, thread)
    st.title("Sales Performance Advisor")
    st.caption("Fictional demo data and playbook. You make the final decision.")
    review_tab, plans_tab = st.tabs(["Sales review", "Action plans"])
    with review_tab:
        question = st.chat_input("Ask a follow-up, or try “Offer 40% off”", max_chars=2000)
        if question:
            send(agent, thread, question)
        response = st.session_state.get("response")
        if response:
            message = response.get("message")
            if message:
                if response["type"] in ("discount", "question"):
                    st.info(message)
                else:
                    st.write(message)
            if response.get("type") == "policy" and response["guidance"]["source"]:
                st.caption(response["guidance"]["source"])
        if analysis := st.session_state.get("analysis"):
            show_analysis(analysis, agent.data)
        elif not response:
            st.info("Choose your filters and select Run review to see the sales results.")
    with plans_tab:
        action_plans(agent, thread)


def main():
    st.set_page_config(page_title="Sales Performance Advisor", layout="wide")
    review_id = st.query_params.get("review")
    if not review_id or not re.fullmatch(r"[0-9a-f]{32}", review_id):
        review_id = uuid4().hex
        st.query_params["review"] = review_id
    thread = f"streamlit-{review_id}"
    if st.session_state.get("thread") != thread:
        for key in ("response", "analysis", "plan_feedback"):
            st.session_state.pop(key, None)
        st.session_state.thread = thread

    database = Path(os.environ.get("SALES_ADVISOR_DATABASE", DEFAULT_DB))
    store = None
    try:
        database.parent.mkdir(parents=True, exist_ok=True)
        store = Store(database)
        agent = Agent(SalesData(DEFAULT_DATA), Playbook(DEFAULT_DATA / "Fictional_Sales_Playbook.pdf"), store)
        if not agent.data.keys:
            st.error("The sales and target files contain no records.")
            return
        if "analysis" not in st.session_state and (analysis := store.state(thread)["analysis"]):
            st.session_state.analysis = analysis
        dashboard(agent, thread)
    except (OSError, ValueError, sqlite3.Error) as error:
        st.error(f"Could not load the sales review: {error}")
    finally:
        if store is not None:
            store.close()


main()
