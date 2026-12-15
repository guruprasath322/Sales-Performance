"""Optional training interface. All decisions come from decision.py."""
import streamlit as st

from decision import FILE_ERRORS, available_options, previous_request, request_advice

st.set_page_config(page_title="Sales review", page_icon="📊", layout="centered")


def clear_result():
    st.session_state.pop("result", None)


def fill_example():
    clear_result()
    st.session_state.update(region="South", product="Tab-X", month="2026-09",
                            comparison="2026-08", channel=None, discount="")


def move_back():
    scope = st.session_state.result["scope"]
    try:
        earlier = previous_request(scope)
    except ValueError as error:
        st.session_state["date_error"] = str(error)
    else:
        st.session_state.update(month=earlier["month"], comparison=earlier["comparison"])
    clear_result()


def pct(number):
    return "Unavailable" if number is None else f"{number:.2f}%"


def display_result(result):
    st.subheader("Advice or recommendation")
    if result["status"] in ("needs_input", "source_error", "no_match", "insufficient_evidence"):
        st.warning(result["message"])
    else:
        st.write(result["message"])
    if result["discount"]:
        st.info(result["discount"]["message"])
    for action in result["advice"]:
        with st.container(border=True):
            st.markdown(f"**{action['issue'].capitalize()}** · {action['region']} / {action['product']}")
            st.write(action["action"])
            st.caption(f"Observed {pct(action['value'])} · Limit {pct(action['limit'])} · {action['source']}")
    if result["totals"]:
        columns = st.columns(4)
        for column, (label, key) in zip(columns, [
            ("Target reached", "target_achievement"), ("Growth", "growth"),
            ("Gross margin", "gross_margin"), ("Return rate", "return_rate")
        ]):
            column.metric(label, pct(result["totals"][key]))
        if len(result["metrics"]) > 1:
            with st.expander("Rates by product and region"):
                st.table([{"Selection": row["record"], "Target": pct(row["target_achievement"]),
                           "Growth": pct(row["growth"]), "Margin": pct(row["gross_margin"]),
                           "Returns": pct(row["return_rate"])} for row in result["metrics"]])
                st.table([{"Region": row["region"], "Target": pct(row["target_achievement"]),
                           "Growth": pct(row["growth"]), "Margin": pct(row["gross_margin"]),
                           "Returns": pct(row["return_rate"])} for row in result["regional_totals"]])

    st.subheader("Rules applied")
    if not result["rules_applied"]:
        st.write("No sales checks could be completed.")
    for rule in result["rules_applied"]:
        observed = f" · Observed {pct(rule['value'])}" if "value" in rule else ""
        st.write(f"{rule['record']} · {rule['rule'].capitalize()} · {rule['result'].replace('_', ' ')}")
        st.caption(f"{rule['condition']}{observed} · {rule['source'] or 'No verified source'}")

    st.subheader("Evidence and sources")
    scope = result["scope"]
    if result["metrics"]:
        st.write(f"{scope['month']} compared with {scope['comparison']} · Amounts in demo money units")
    if not result["evidence"]:
        st.write("No records were used.")
    for row in result["evidence"]:
        if "source" in row:
            st.caption(row["source"])
            continue
        with st.expander(row["record"], expanded=len(result["metrics"]) == 1):
            for key, value in row["inputs"].items():
                shown = f"{value:,}" if value is not None else "Unavailable"
                st.text(f"{key.replace('_', ' ').capitalize()}  {shown}")
            for key, refs in row["references"].items():
                st.caption(f"{key.capitalize()} · {', '.join(refs) or 'No verified row'}")
    for campaign in result["campaigns"]:
        st.write(f"{campaign['channel']} · {campaign['region']} / {campaign['product']}")
        for month, row in campaign["periods"].items():
            st.write(f"{month} — {row['campaign_units']:,} units, {row['campaign_revenue']:,} revenue")
            st.caption(", ".join(row["sources"]))

    st.subheader("Missing or invalid information")
    if not result["missing_information"]:
        st.write("No gaps found for this request.")
    for gap in result["missing_information"]:
        st.warning(gap)
    st.subheader("Limitations")
    for limitation in result["limitations"] + result["unresolved_items"]:
        st.write(limitation)
    st.subheader("Human review")
    if result["human_review_needed"]:
        st.info("Required. A person checks the evidence and decides what to do. Nothing has been approved or carried out.")
    else:
        st.info("No decision yet. Correct the request and ask again.")


def main():
    st.title("Sales performance review")
    st.caption("Training exercise · Fictional data · Trainer approval to be confirmed")
    try:
        choices = available_options()
    except FILE_ERRORS as error:
        st.error(f"Could not read the project data. Check the data folder. {error}")
        return

    st.write("Choose a region and product, then enter a review month and an earlier comparison month.")
    example, previous = st.columns(2)
    if "South" in choices["region"] and "Tab-X" in choices["product"]:
        example.button("Load South / Tab-X example", on_click=fill_example)
    last = st.session_state.get("result")
    if last and last["metrics"]:
        previous.button("Load previous month", on_click=move_back)
    if "date_error" in st.session_state:
        st.warning(st.session_state.pop("date_error"))

    left, right = st.columns(2)
    region = left.selectbox("Region (required)", choices["region"], index=None, key="region",
                            format_func=lambda v: "All regions" if v == "all" else v, on_change=clear_result)
    product = right.selectbox("Product (required)", choices["product"], index=None, key="product",
                              format_func=lambda v: "All products" if v == "all" else v, on_change=clear_result)
    month = left.text_input("Review month (required)", placeholder="YYYY-MM", key="month", on_change=clear_result)
    comparison = right.text_input("Comparison month (required)", placeholder="YYYY-MM", key="comparison",
                                  on_change=clear_result)
    if choices["month"]:
        st.caption(f"Sales and target file range: {choices['month'][-1]} to {choices['month'][0]}.")
    channel = left.selectbox("Campaign channel (optional)", choices["channel"], index=None,
                             placeholder="Skip campaign comparison", key="channel", on_change=clear_result)
    discount = right.text_input("Proposed discount % (optional)", placeholder="Leave blank to skip",
                                key="discount", on_change=clear_result)
    if st.button("Get advice", type="primary"):
        st.session_state.result = request_advice(region, product, month, comparison,
                                                 channel=channel, discount=discount)
        st.rerun()
    if "result" in st.session_state:
        display_result(st.session_state.result)


if __name__ == "__main__":
    main()
