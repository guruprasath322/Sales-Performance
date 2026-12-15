# Sales Performance Advisory Agent

A local sales dashboard and command-line advisor for the [project brief](Project_11_Sales_Performance_Advisory_Agent.md). Both interfaces use one Python agent, the same source files and a local SQLite database. The supplied figures and playbook are fictional. A person makes the final decision.

## Start the web dashboard

With Python 3.10 or later, install the dependencies once from the project folder.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./start-sales-advisor --web
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). For later sessions run just `./start-sales-advisor --web`. To choose another port, add `--port 8080`. Press **Ctrl+C** in the terminal to stop the server. On Windows use `.venv\Scripts\python.exe -m sales_advisor.web` after installing the requirements with that interpreter.

### Review sales

1. **Overview** opens the latest two available months with Tab-X across all regions. Change the region, product or months to update results. The comparison must precede the review. Click a metric for its inputs and definition. Changes in rates use percentage points (pp).
2. **Recommended actions** lists quality checks first. Open **Evidence** to inspect the source rows, missing inputs and playbook checks. **Sales details** and **Regional totals** show the underlying comparisons. **Export CSV** downloads the current view.
3. **Campaigns** compares matching channel records. The sales figures already include campaign revenue. Incomplete comparisons are flagged and excluded from campaign results.
4. **Ask advisor** accepts the examples below. **Playbook** opens the matched rules and the original file.
5. **Create plan** lets you assign an owner and date. Review the figures before choosing **Confirm and save**. **Action plans** shows the draft and saved records for this review.

The browser remembers the last review on this computer. Use **SR** to copy its link or start a separate review. Existing browser review IDs still work as the `?review=` parameter on the new local address. Keep links private. The app binds to loopback for local use and does not include user accounts or public hosting.

## Start the agent in Terminal

```sh
./start-sales-advisor
```

Use `.venv/bin/python -m sales_advisor` directly, or `.venv\Scripts\python.exe -m sales_advisor` on Windows.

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

- The default data folder under `outputs/` contains the two CSVs, two Excel workbooks, and fictional playbook PDF.
- Use `./start-sales-advisor --thread practice` to start or resume a separate chat. Chat history, analysis, and plans are stored in `.sales-advisor/history.sqlite3`.
- Both interfaces accept `--data-dir` and `--database`. The web server also reads `SALES_ADVISOR_DATABASE` if no database argument is supplied. Restart after changing the source files.
- An alternate folder may use `sales.csv`, `targets.csv`, `margins.xlsx` and `campaigns.xlsx` with the same columns as the bundled files. The supplied `synthetic_` names take precedence. Use non-negative whole numbers for counts and money amounts.
- Use a text-based `Sales Playbook.pdf`, `sales_playbook.pdf` or `sales_playbook.docx`. Keep the supplied headings and threshold wording, with each heading in its own line or Word paragraph. PDF citations include a page. Word citations use section headings. Scans and arbitrary policy formats need separate extraction rules.
- Use `--ask "your question" --json` for a single structured response. Add `--database path/to/history.sqlite3` to select a separate local database.

## How the ten steps work

| Step | Implementation |
| --- | --- |
| 1. Build a retriever | Reads PDF or DOCX playbooks, indexes sections, and keeps source references. |
| 2. Look up records | Matches sales, returns, targets, costs, and campaigns by the selected period and scope. Reports conflicting records with their sources. |
| 3. Calculate measures | Calculates target achievement, growth, gross margin, and return rate. Regional rates use totals for each calculation. Incomplete inputs leave the affected rate unavailable. |
| 4. Save a plan | Records the issue, supporting figures, proposed action, owner, review date, source references, creation time, and unique ID after confirmation. |
| 5. Store agent state | Saves each chat's messages, filters, calculated results, guidance, recommendations, and draft. |
| 6. Ask for missing information | Requests a review month, comparison month, region, and product. Campaign comparison also needs a channel. |
| 7. Route issues | Sends high returns to quality checks, low margins to cost or pricing review, and low revenue to demand review. |
| 8. Grade and rewrite retrieval | Looks for issue guidance scoped to the product and channel, with one fallback to a general rule. An unresolved rule cannot support a recommendation. |
| 9. Remember follow-ups | Keeps filters in each chat. A previous-month request moves the review and comparison months back. |
| 10. Apply rules and test | Provides evidence-based suggestions and withholds unsupported discount advice. The test suite covers the guide's scenarios. |

FastAPI and Uvicorn serve the dashboard and JSON endpoints. The browser uses local HTML, CSS, JavaScript and SVG. Python reads the workbooks with openpyxl, PDF text with pypdf and Word paragraphs from the document XML. No API key or frontend build is needed. The conversation is rule-based. A different policy or reporting definition may require changes to the parser and calculation rules before use.

## Run the tests

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

The suite also runs with `.venv/bin/python -m unittest discover -s tests -v`. It uses temporary databases for the agent and web API, leaving existing reviews untouched.
