# Sales Performance Advisory Agent

A local web dashboard for reviewing sales, targets, growth, gross margin, returns, and campaign comparisons. It shows the supporting records and suggests what a sales reviewer should investigate. A person decides whether to act.

## Run the web dashboard

Use Python 3.10 or later. Open a terminal in this project folder and run on macOS or Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m sales_advisor.web
```

On Windows, create the environment with `py -m venv .venv` and use `.venv\Scripts\python.exe` in the last two commands. Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Use `--port 8080` if port 8000 is busy. Press Ctrl+C to stop the server.

## Try a review

1. In **Overview**, select **South**, **Tab-X**, **September 2026**, and **August 2026**. The comparison month must be earlier than the review month.
2. Check the results. Revenue was **960,000** against a target of **1,100,000**, or **87.27%** of target. Growth was **−20.00%**, gross margin was **20.00%**, and returns were **8.75%**. The quality review appears first because returns exceeded the **8%** demo threshold.
3. Open **Evidence** to see the source rows, rule and gaps. **Sales details** and **Regional totals** show the wider results. Use **Export CSV** to download the current view.
4. In **Ask advisor**, try `What about last month?` to keep South and Tab-X while shifting both periods. Try `Offer 40% off` to see the request declined with a citation to the **10%** demo cap.
5. Open **Campaigns** to compare channel results. Campaign figures are already included in sales. Open **Action plans** to view saved plans. From a recommendation, use **Create plan**, enter an owner and review date, then verify the draft before selecting **Confirm and save**.

For missing-data examples, compare September with August 2026 for **West / Vela-D1** (zero target), **East / Vela-D1** (zero prior sales), or **West / Tovin-D3** (missing unit cost). The affected metric should be unavailable.

## How it works

| Component | Role |
| --- | --- |
| `sales_advisor/static/` | HTML, CSS, JavaScript, and charts for the browser. No frontend build step is required. |
| `sales_advisor/web.py` | FastAPI serves the dashboard and API. Uvicorn runs the local server. |
| `sales_advisor/sources.py` | Reads CSV, Excel and playbook records. Matches the scope and returns source references and gaps. |
| `sales_advisor/metrics.py` and `agent.py` | Calculate rates, apply the demo rules, preserve review context, and propose actions. |
| `sales_advisor/store.py` | Stores review history and confirmed action plans in local SQLite. |

The app binds to localhost. Review history and plans are stored in `.sales-advisor/history.sqlite3` by default. Use `--database` or `SALES_ADVISOR_DATABASE` to select a different database. The optional `--data-dir` flag selects a different input folder. Restart the server after changing the inputs.

The demo data and playbook are fictional. Trainer approval of the decision plan and playbook is to be confirmed. The course prompt specifies Streamlit, so verify that the trainer accepts the web-only interface before making the final submission.

## Run the dashboard tests

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
```

Tests write to temporary databases.

## Submission contents

- `KnowledgeSource/` contains two training CSVs, two Excel workbooks and the fictional sales playbook.
- `Reference/` contains the project guide, project plan, data-source plan, file-review results, tool list and decision plan.
- `Src/` contains the standalone LangChain lookup tools, LangGraph workflow, optional language adapter and demo exercises.
- `Example LangGraph Result.json` shows a clarification followed by a completed review.

## Run the standalone course workflow

```sh
.venv/bin/python -m pip install -r requirements-workflow.txt
.venv/bin/python Src/check_decisions.py
.venv/bin/python Src/check_workflow.py
.venv/bin/python Src/tool_exercise.py
```

The web dashboard calls the Python agent directly. The separate LangGraph workflow uses LangChain lookups and short-term thread memory to demonstrate the same rules. Its state resets when the process exits. The tools exercise demonstrates a duplicate-safe save to `review_results.sqlite3`.

The optional language adapter in `Src/language.py` requires a trainer-approved provider and credentials. Set `SALES_APPROVED_CHAT_FACTORY` to the import path of a trusted model factory in `module:factory` form. The factory reads credentials from the approved provider's environment. The local dashboard works without a model connection.
