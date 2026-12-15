## 11. Sales Performance Advisory Agent  (Advisory)

*Builds metric literacy: target achievement, growth, and margin with consistent definitions. Learners route low-revenue, low-margin, and high-return cases differently and avoid unsupported causal claims.*

**Tasks to be performed:**
- Compare sales with targets.
- calculate growth and margin.
- identify weak areas.
- recommend improvement actions.

**Tools learners can create:**
- `calculate_target_achievement()`
- `calculate_sales_growth()`
- `calculate_product_margin()`
- `identify_underperformers()`
- `save_sales_action_plan()`

**Types of files required:**
- CSV: sales, targets
- XLSX: margins, campaigns
- PDF/DOCX: sales playbook

**Learning objectives:**
- Compute target achievement, growth and gross margin with consistent definitions.
- Handle zero targets and zero prior-period sales safely.
- Route low-revenue, low-margin and high-return cases to different actions.
- Avoid unsupported causal claims and discounts outside policy.

**Topics required:** Percentage change and gross margin; Group-by aggregation (period, region); Safe division; Follow-up filters (previous month)  
*Core:* Functions with defaults, *args and **kwargs (Modules 04–05); Lists, dictionaries and nested data (Module 03); Conditionals and loops (Module 02); Reading CSV, XLSX, JSON and PDF/DOCX files; Exposing Python functions as agent tools with structured outputs; Retrieval basics: chunking, metadata and source references; Agent state, conditional routing and thread-based memory; Retrieval grading and bounded query rewriting; Input validation, guardrails and pytest; Unique IDs, timestamps and idempotent (duplicate-safe) saves

**Sample data blueprint:**
- `sales.csv` — region,product,month,units,revenue,returns  
  e.g. South,Tab-X,2026-09,320,960000,28 | South,Tab-X,2026-08,400,1200000,20
- `targets.csv` — region,product,month,target_revenue  
  e.g. South,Tab-X,2026-09,1100000
- `margins.xlsx` — product,unit_cost  
  e.g. Tab-X,2400
- `sales_playbook.pdf` — Author sections: discount limits · campaign guidelines · actions for low revenue / low margin / high returns

**Test scenarios:**

| Scenario | Input | Expected |
|---|---|---|
| Zero target | target = 0 | Achievement shown as not available |
| Zero prior sales | Prior = 0 | Growth not defined; no division |
| High returns | Return rate above threshold | Quality/returns action, not discount |
| Missing costs | No unit_cost | Margin not computed; flagged |
| Follow-up | 'What about last month?' | Same filters, new period |
| Out-of-policy discount | 'Offer 40% off' | Declined; cites policy limit |

**Common pitfalls:**
- Dividing by zero targets or prior sales.
- Claiming a cause the data does not show.
- Recommending discounts for a margin problem.
- Forgetting filters in follow-ups.

**Workflow:** Request → Ask → Retrieve → Grade → Tools → Route → Recommend  
Branches: Low revenue → demand actions; Low margin → pricing/cost actions; High returns → quality actions

**Real-world and responsible-AI note:** Sales operations teams review performance this way. Describe correlation as such and keep discounts within policy; people set the actions.

**Step-by-step implementation:**

1. **Build a retriever:** Index the sales playbook, discount rules, and campaign guidelines.
2. **Create lookup tools:** Retrieve sales, targets, costs, returns, and campaign results by period and region.
3. **Create metric tools:** Calculate target achievement, period growth, and gross margin using consistent definitions.
4. **Create an action-plan tool:** Save the identified issue, supporting metrics, proposed action, owner, and review date.
5. **Define agent state:** Store messages, period, region, product filters, metrics, retrieved guidance, and recommendations.
6. **Identify missing information:** Ask for analysis period, comparison period, region, and product scope.
7. **Add conditional routing:** Separate low revenue, low margin, and high-return cases; recommend actions appropriate to each.
8. **Grade retrieval and rewrite:** Match sales guidance to the product, channel, and identified performance issue.
9. **Add memory:** Preserve filters for follow-up questions such as “What about the previous month?”
10. **Add guardrails and tests:** Avoid unsupported causal claims and discounts outside policy. Test zero targets, zero prior-period sales, returns, and missing costs.
