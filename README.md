# Sales Performance Advisory Agent

A local Python agent that reads the demo sales files and explains what a sales reviewer could check next. The playbook and data are fictional. A person makes the final decision.

## Open the Streamlit dashboard

From this project folder, run:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run streamlit_app.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit. Select a region, product, and month, then choose **Run review**. Use the follow-up box for questions and **Action plans** to review and save a recommendation. Keep the URL for the same review if you want to return to its saved plans. The browser interface uses the same data, playbook, and rules as the Terminal version.

## Start the agent in Terminal

Open Terminal in this project folder and run:

```sh
./start-sales-advisor
```

The launcher uses the Python dependencies already available in this Codex workspace. If you move the project to another computer, install the dependencies once with Python 3.10 or later:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./start-sales-advisor
```

On Windows, use `.venv\Scripts\python.exe` to install the dependencies and run `-m sales_advisor` from this folder.

## Try the demo

| Type at the prompt | What to expect |
| --- | --- |
| `Review South Tab-X for 2026-09 versus 2026-08` | Sales reached 87.27% of the target and returns were 8.75%. The quality check appears first. |
| `What about last month?` | Keeps South and Tab-X. Compares August with July. |
| `Review campaigns South Tab-X Online store for 2026-09 versus 2026-08` | Shows campaign figures separately and cites the campaign guidance. |
| `Offer 40% off` | Declines and cites the 10% demo cap. |
| `Review North all products for 2026-09 versus 2026-08` | Shows results by product and a regional summary. |
| `policy low margin` | Shows the playbook section and page reference. |

To save a plan, run the first review again. Type `save 1 | Demo reviewer | 2027-01-15` to prepare a draft for recommendation 1. Check the issue, action, owner, and review date, then type `confirm save`. Type `plans` to view saved plans or `cancel` to drop a draft. Saving the same plan again returns its existing reference.

Try `Review sales` to see how the agent asks for missing details. Start a new request with `Review` or keep the current scope with a follow-up. You can also enter filters directly, for example `region=South product=Tab-X month=2026-09 comparison=2026-08`. Use `channel=none` to clear a channel filter.

## Files and storage

- The default data folder under `outputs/` contains the two CSVs, two Excel workbooks, and fictional playbook PDF. The launcher loads them when it starts. Restart it after editing the files.
- Use `./start-sales-advisor --thread practice` to start or resume a separate chat. Chat history, analysis, and plans are stored in `.sales-advisor/history.sqlite3`.
- Use `--data-dir` to point to another folder that follows the same filenames, columns, and text-based PDF layout. The demo uses non-negative whole numbers for units, costs, and revenue.
- Use `--ask "your question" --json` for a single structured response. Add `--database path/to/history.sqlite3` to select a separate local database.

## How the ten steps work

| Step | Implementation |
| --- | --- |
| 1. Build a retriever | Reads the playbook PDF, indexes sections, and keeps page and section references. |
| 2. Look up records | Matches sales, returns, targets, costs, and campaigns by the selected period and scope. Reports conflicting records with their sources. |
| 3. Calculate measures | Calculates target achievement, growth, gross margin, and return rate. Regional rates use totals for each calculation. Incomplete inputs leave the affected rate unavailable. |
| 4. Save a plan | Records the issue, supporting figures, proposed action, owner, review date, source references, creation time, and unique ID after confirmation. |
| 5. Store agent state | Saves each chat's messages, filters, calculated results, guidance, recommendations, and draft. |
| 6. Ask for missing information | Requests a review month, comparison month, region, and product. Campaign comparison also needs a channel. |
| 7. Route issues | Sends high returns to quality checks, low margins to cost or pricing review, and low revenue to demand review. |
| 8. Grade and rewrite retrieval | Looks for issue guidance scoped to the product and channel, with one fallback to a general rule. An unresolved rule cannot support a recommendation. |
| 9. Remember follow-ups | Keeps filters in each chat. A previous-month request moves the review and comparison months back. |
| 10. Apply rules and test | Provides evidence-based suggestions and withholds unsupported discount advice. The test suite covers the guide's scenarios. |

The stack is Python, SQLite, openpyxl for Excel, and pypdf for the playbook. The conversation uses rule-based input and requires no API key. The calculations and discount checks follow the supplied demo playbook. A different policy or reporting definition may require changes to the parser and calculation rules before use.

## Run the tests

With the project environment active, run `python -m unittest discover -s tests -v`. The same tests can also run with `python -m pytest -q` if pytest is installed.
