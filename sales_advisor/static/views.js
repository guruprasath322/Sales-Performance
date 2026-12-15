import { esc, icon, month, number, percent, select, title } from './ui.js';
import { kpis, trend, breakdown } from './charts.js';

export function defaultScope(options) {
  const [current, prior] = options.months;
  return {region: 'all', product: options.products.includes('Tab-X') ? 'Tab-X' : 'all',
    month: current, comparison: prior || previous(current)};
}
export function previous(value) {
  const date = new Date(value + '-01T00:00:00Z');
  date.setUTCMonth(date.getUTCMonth() - 1);
  return date.toISOString().slice(0, 7);
}

function filters({options, scope}, campaigns) {
  const s = {...defaultScope(options), ...scope};
  const months = [...new Set([...options.months, s.month])].sort().reverse();
  const earlier = months.filter(m => m < s.month);
  if (!earlier.length) earlier.push(previous(s.month));
  if (s.comparison < s.month && !earlier.includes(s.comparison)) earlier.push(s.comparison);
  const choose = (key, label, values, symbol) => select(key, label, ['all', ...values], s[key], symbol,
    v => v === 'all' ? 'All ' + label.toLowerCase() + 's' : v);
  return `<div class="filters" role="group" aria-label="Review filters">
    <div class="filter-pair">
      ${choose('region', 'Region', options.regions, 'globe')}
      ${choose('product', 'Product', options.products, 'box')}
    </div>
    <div class="filter-pair dates">
      ${select('month', 'Review month', months, s.month, 'calendar', v => month(v))}
      <span>vs</span>
      ${select('comparison', 'Comparison month', earlier, s.comparison, 'calendar', v => month(v))}
    </div>
    ${campaigns && options.channels.length ? select('channel', 'Campaign channel', options.channels, s.channel, 'megaphone') : ''}
    <button class="bare reset" data-action="reset" title="Reset filters" aria-label="Reset">${icon('reset', 16)}Reset</button>
    ${!scope.month || !scope.comparison || !scope.region || !scope.product || s.comparison >= s.month ?
      '<button class="primary" data-action="apply">Run review</button>' : ''}
  </div>`;
}

export function issueTag(issue) {
  const kind = {'high returns': 'negative', 'low margin': 'purple', 'low revenue': 'orange'}[issue];
  return `<span class="tag ${kind}">${esc(title(issue))}</span>`;
}
export function reason(rec) {
  const v = rec.supporting_values;
  if (rec.issue === 'high returns')
    return `${number(v.returns)} of ${number(v.units)} units returned (${percent(rec.value)}), above ${rec.limit}%.`;
  if (rec.issue === 'low margin')
    return `Margin of ${percent(rec.value)} is below ${rec.limit}%. Product cost was ${number(v.product_cost)} on ${number(v.revenue)} in sales.`;
  return `${percent(rec.value)} of target reached, a shortfall of ${number(v.target_revenue - v.revenue)}.`;
}
export const empty = text => `<p class="empty">${esc(text)}</p>`;
export function gaps(item) {
  const notices = [...item.gaps];
  for (const [issue, check] of Object.entries(item.checks || {})) {
    if (!check.guidance.source) notices.push('No verified playbook rule for ' + issue + '.');
  }
  return notices;
}

function dataGaps(items) {
  const missing = items.filter(i => gaps(i).length);
  if (!missing.length) return '';
  return `<details class="warning"><summary>${icon('alert')}Data gaps in ${missing.length}
    ${missing.length === 1 ? 'result' : 'results'} · ${esc(gaps(missing[0])[0])}</summary>
    ${missing.map(item => `<p><strong>${esc(item.region)} / ${esc(item.product)}</strong> — ${gaps(item).map(esc).join(' ')}</p>`).join('')}</details>`;
}

function actions(analysis) {
  if (!analysis.recommendations.length) return empty(analysis.message);
  return `<div class="action-rows">${analysis.recommendations.map((rec, i) =>
    `<div class="action-row">
      <div>${issueTag(rec.issue)}</div>
      <strong>${esc(rec.region)} <span>·</span> ${esc(rec.product)}</strong>
      <div class="advice"><strong>${esc(rec.action)}</strong><p>${reason(rec)}
        <button class="text" data-action="evidence" data-index="${analysis.items.findIndex(item => item.region === rec.region && item.product === rec.product)}">Evidence</button></p></div>
      <button class="secondary compact" data-action="create" data-index="${i}">${icon('plus', 16)}Create plan</button>
    </div>`).join('')}</div>`;
}

export function table(headers, rows) {
  return `<div class="scroll"><table><thead><tr>${headers.map(header => `<th>${header}</th>`).join('')}</tr></thead>
    <tbody>${rows.map(row => `<tr>${row.map(value => `<td>${value}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}

function resultTable(analysis, regional) {
  const rows = regional ? analysis.regional_summary : analysis.items;
  return table(['Region', regional ? 'Products' : 'Product', 'Revenue', 'Target', 'Achieved', 'Growth',
    'Margin', 'Returns', regional ? 'Data' : 'Sources'], rows.map((item, index) => [
    esc(item.region), regional ? item.product_count : esc(item.product), number(item.values.revenue),
    number(item.values.target_revenue), percent(item.target_achievement), percent(item.growth),
    percent(item.gross_margin), percent(item.return_rate),
    regional ? (item.gaps.length ? 'Gaps flagged' : 'Complete') :
      `<button class="text" data-action="evidence" data-index="${index}">Evidence</button>`,
  ]));
}

export function results(analysis, tab) {
  const choices = ['Recommended actions', 'Sales details', 'Regional totals'];
  return `<div class="tabs">${choices.map((label, i) => `<button data-action="tab" aria-pressed="${tab === i}" data-index="${i}">
    <span class="full-label">${label}</span><span class="short-label">${['Actions', 'Details', 'Regions'][i]}</span>
    ${i ? '' : `<span class="count">${analysis.recommendations.length}</span>`}</button>`).join('')}</div>
    ${tab === 0 ? actions(analysis) : resultTable(analysis, tab === 2)}`;
}

function overview(state, ui) {
  const a = state.analysis;
  if (!a?.items.length) return empty(a?.message || 'Complete your selection to run a sales review.');
  return kpis(state) + `<div class="charts">
    <section class="card chart" id="trend">${trend(state.history, ui.range)}</section>
    <section class="card chart" id="breakdown">${breakdown(a.items, ui.dimension)}</section>
  </div>` + dataGaps(a.items) + `<section class="card results" id="results">${results(a, ui.tab)}</section>`;
}

function campaignView({analysis, scope, options}) {
  const c = analysis?.campaigns;
  if (!options.channels.length) return empty('The campaign workbook contains no channels.');
  if (!c) return empty('Choose a channel and two months to compare campaigns.');
  const periods = [scope.month, scope.comparison];
  const rows = c.rows.map(row => {
    const [now, prior] = periods.map(m => row.periods[m]);
    return [esc(row.region), esc(row.product), esc(row.channel), number(now.campaign_units), number(prior.campaign_units),
      number(now.campaign_revenue), number(prior.campaign_revenue),
      percent(prior.campaign_revenue ? (now.campaign_revenue / prior.campaign_revenue - 1) * 100 : null)];
  });
  const sources = c.rows.flatMap(row => periods.flatMap(m => row.periods[m].sources));
  return `<section class="card campaign">
    <h2>Campaign results</h2>
    <p>${esc(analysis.note || 'Campaign revenue and units are included in the sales totals.')}</p>
    ${c.gap ? `<div class="warning">${esc(c.gap)}${(c.coverage || []).map(item => `<p>${esc(item)}</p>`).join('')}</div>` : ''}
    ${rows.length ? table(['Region', 'Product', 'Channel', ...periods.map(m => month(m) + ' units'),
      ...periods.map(m => month(m) + ' revenue'), 'Growth'], rows) : ''}
    <details><summary>Campaign evidence and guidance</summary><p>${esc(c.guidance.text)}</p>
      ${[c.guidance.source, ...sources].filter(Boolean).map(v => `<p class="source">${esc(v)}</p>`).join('')}
    </details></section>`;
}

export function planDetails(plan) {
  return `<div class="plan-summary">${issueTag(plan.issue)}
    <h3>${esc(plan.region)} · ${esc(plan.product)}</h3>
    <p>${month(plan.month)} vs ${month(plan.comparison)}${plan.channel ? ' · ' + esc(plan.channel) : ''}</p>
    <p>${reason(plan)}</p><strong>${esc(plan.action)}</strong>
    <p class="source">${esc(plan.source)}</p>
    ${plan.owner ? `<dl><dt>Plan owner</dt><dd>${esc(plan.owner)}</dd><dt>Review date</dt><dd>${esc(plan.review_date)}</dd></dl>` : ''}
    ${plan.id ? `<p class="source">Saved ${esc(new Date(plan.created_at).toLocaleString())}<br>Reference · ${esc(plan.id)}</p>` : ''}
    </div>`;
}

function plansView({plans, draft, analysis}) {
  const draftCard = draft ? `<div class="card pending"><div><strong>Draft awaiting confirmation</strong>
    <p>${esc(draft.region)} · ${esc(draft.product)} · ${esc(title(draft.issue))} · ${esc(draft.owner)}</p></div>
    <button data-action="draft" class="primary">Review draft</button></div>` : '';
  const rows = plans.map((plan, i) => [issueTag(plan.issue), esc(plan.region), esc(plan.product), month(plan.month),
    esc(plan.owner), esc(plan.review_date), `<button data-action="saved" data-index="${i}" class="text">View plan</button>`]);
  return draftCard + `<section class="card plans"><div class="card-title"><h2>Saved plans <span class="count">${plans.length}</span></h2>
    ${analysis?.recommendations.length ? '<button class="secondary compact" data-action="choose">View recommendations</button>' : ''}</div>
    ${plans.length ? table(['Issue', 'Region', 'Product', 'Month', 'Owner', 'Review date', 'Details'], rows) :
      empty('No saved plans in this review. Choose a recommended action, assign an owner and confirm the draft.')}
    </section>`;
}

export function page(state, ui) {
  const campaigns = ui.page === 'campaigns', plans = ui.page === 'plans';
  const name = campaigns ? 'Campaign performance' : plans ? 'Action plans' : 'Sales performance';
  const canExport = plans ? state.plans.length : campaigns ? state.analysis?.campaigns?.rows.length : state.analysis?.items.length;
  return `<div class="page-head"><div class="heading"><h1>${name}</h1>
    ${state.options.demo ? '<span class="demo">Demo data</span>' : ''}</div>
    <div class="buttons"><button data-action="export" class="secondary" ${canExport ? '' : 'disabled'}>${icon('download')}Export CSV</button>
    <button data-action="chat" class="primary">${icon('spark')}Ask advisor</button></div></div>
    ${plans ? plansView(state) : filters(state, campaigns) + (campaigns ? campaignView(state) : overview(state, ui))}
    <footer>Amounts in demo money units · Rates use group totals · A reviewer makes the final decision.</footer>`;
}
