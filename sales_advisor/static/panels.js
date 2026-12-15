import { esc, icon, month, number, percent, scopeLabel, title } from './ui.js';
import { gaps, planDetails } from './views.js';

export const panel = document.querySelector('#panel');
export function showPanel(heading, body, type = '') {
  panel.className = type;
  panel.innerHTML = `<div class="panel-heading"><h2 id="panel-title">${heading}</h2>
    <button class="bare close" data-action="close" aria-label="Close">${icon('close', 21)}</button></div>
    <div class="panel-body">${body}</div><p id="panel-error" role="alert"></p>`;
  if (!panel.open) panel.showModal();
  panel.scrollTop = 0;
}
function references(sources) {
  return Object.values(sources ?? {}).flat().map(source => `<p class="source">${esc(source)}</p>`).join('');
}
export function policyPanel(state) {
  showPanel('Sales playbook', `<p>Guidance for ${scopeLabel(state.scope)}.</p>
    <a href="/playbook" target="_blank" rel="noopener" class="secondary">${icon('book')}Open playbook ${esc(state.options.playbook)}</a>
    ${Object.entries(state.policy).map(([topic, rule]) =>
      `<details><summary>${esc(title(topic))}</summary><p>${esc(rule.text || 'No verified rule for this selection.')}</p>
      <p class="source">${esc(rule.source)}</p></details>`).join('')}`);
}

function values(item) {
  const v = item.values;
  const data = {
    'Revenue': number(v.revenue), 'Target': number(v.target_revenue), 'Comparison revenue': number(v.prior_revenue),
    'Units sold': number(v.units), 'Units returned': number(v.returns),
    ...(Object.hasOwn(item, 'unit_cost') ? {'Unit cost': number(item.unit_cost)} : {}),
    'Total product cost': number(v.product_cost), 'Target achievement': percent(item.target_achievement),
    'Sales growth': percent(item.growth), 'Gross margin': percent(item.gross_margin), 'Return rate': percent(item.return_rate),
  };
  return `<dl>${Object.entries(data).map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>`;
}
export function metricPanel(state, key) {
  const copy = {
    revenue: ['Total revenue', 'Revenue is the sum of matched sales. Growth divides the change in revenue by comparison revenue.'],
    target_achievement: ['Target achievement', 'Revenue divided by the revenue target, shown as a percentage. A zero target has no achievement rate.'],
    gross_margin: ['Gross margin', 'Subtract units sold times unit cost from revenue, then divide by revenue. A missing cost leaves the group margin unavailable.'],
    return_rate: ['Return rate', 'Units returned divided by units sold. A lower return rate means fewer returns per unit sold.'],
  }[key];
  showPanel(copy[0], `<p>${scopeLabel(state.scope)}</p><p>${copy[1]}</p>
    <p>Changes in rates are shown in percentage points (pp).</p>${values(state.total)}
    ${state.analysis.items.flatMap(i => gaps(i).map(g => `<p class="warning">${esc(i.region)} / ${esc(i.product)} · ${esc(g)}</p>`)).join('')}
    <p class="source">${esc(state.policy.definitions.source)}</p>
    <button class="secondary" data-action="details">View sales details</button>`);
}
export function evidencePanel(state, index) {
  const item = state.analysis.items[index];
  showPanel('Sales evidence', `<h3>${esc(item.region)} · ${esc(item.product)}</h3>
    <p>${month(state.scope.month)} vs ${month(state.scope.comparison)}</p>
    ${gaps(item).map(g => `<p class="warning">${esc(g)}</p>`).join('')}
    ${values(item)}<h3>Source rows</h3>${references(item.sources)}
    <h3>Playbook checks</h3>${Object.entries(item.checks).map(([issue, check]) => `
      <details ${check.status === 'flagged' ? 'open' : ''}><summary>${esc(title(issue))} · ${esc(check.status)}</summary>
      <p>${esc(check.guidance.text || 'No verified guidance.')}</p>
      <p class="source">${esc(check.guidance.source)}</p></details>`).join('')}`);
}
export function planPanel(state, index) {
  const proposal = {...state.analysis.recommendations[index], month: state.scope.month,
    comparison: state.scope.comparison, channel: state.scope.channel};
  showPanel('Create action plan', `${planDetails(proposal)}
    <form id="plan-form" data-index="${index}">
      <label>Plan owner<input name="owner" required maxlength="120" pattern="[^|]+" placeholder="Enter a name" autocomplete="off"></label>
      <label>Review date<input type="date" name="date" required></label>
      <button class="primary">Review draft</button>
    </form>`);
}
export function draftPanel(state) {
  showPanel('Review action plan', `${planDetails(state.draft)}<details><summary>Supporting records</summary>
    ${references(state.draft.evidence)}</details>
    <div class="buttons"><button class="secondary" data-action="discard">Discard draft</button>
    <button class="primary" data-action="confirm">${icon('check')}Confirm and save</button></div>`);
}
export function savedPanel(plan) {
  showPanel('Saved action plan', planDetails(plan) + '<h3>Supporting records</h3>' + references(plan.evidence));
}
export function workspacePanel(state) {
  showPanel('Review workspace', `<p>${scopeLabel(state.scope)}</p>
    <p>This local review keeps its questions, draft and saved plans together. Use its link to reopen it on this computer.</p>
    <div class="buttons"><button class="secondary" data-action="copy">${icon('copy')}Copy review link</button>
    <button class="primary" data-action="new">${icon('plus')}New review</button></div>`);
}
export function chatPanel(state) {
  const suggestions = ['What about last month?', 'Policy low margin', 'Offer 40% off'];
  showPanel(`${icon('spark', 21)} Sales advisor`, `
    <div class="context">${scopeLabel(state.scope) || 'New review'}</div>
    <div class="transcript" role="log">
      <div class="reply">Ask about sales, returns, margins or campaign results. I can also check a proposed discount against the playbook.</div>
      ${state.conversation.map(m => `<div class="question">${esc(m.question)}</div>
        <div class="reply">${esc(m.reply)}${m.source ? `<p class="source">${esc(m.source)}</p>` : ''}</div>`).join('')}
    </div>
    <div class="prompts">${suggestions.map(text =>
      `<button class="secondary compact" data-action="ask" data-value="${esc(text)}">${esc(text)}</button>`).join('')}</div>
    <form id="ask-form">
      <input name="message" aria-label="Ask the sales advisor" placeholder="Ask a follow-up…" required maxlength="2000" autocomplete="off">
      <button class="primary">Send</button>
    </form>`, 'chat');
  const transcript = panel.querySelector('.transcript');
  transcript.scrollTop = transcript.scrollHeight;
  panel.querySelector('input').focus();
}
