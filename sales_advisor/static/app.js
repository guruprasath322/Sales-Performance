import { icon, esc } from './ui.js';
import { breakdown, trend } from './charts.js';
import { defaultScope, page, previous, results } from './views.js';
import { panel, chatPanel, planPanel, draftPanel, policyPanel, evidencePanel, savedPanel, workspacePanel, metricPanel } from './panels.js';
import { download } from './export.js';

const main = document.querySelector('#main');
const notice = document.querySelector('#notice');
const tabs = ['overview', 'campaigns', 'plans'];
const ui = {range: '6', dimension: 'region', page: 'overview', tab: 0, channel: null};
let state, loading = false, timeout;
const url = new URL(location.href);
let review = url.searchParams.get('review') || localStorage.getItem('lastReview') || '';
if (!/^[a-f0-9]{32}$/.test(review)) review = crypto.randomUUID().replaceAll('-', '');
url.searchParams.set('review', review);
history.replaceState(null, '', url);
localStorage.setItem('lastReview', review);
const base = '/api/reviews/' + review;
document.querySelectorAll('i[data-icon]').forEach(el => el.outerHTML = icon(el.dataset.icon));
const currentPage = () => tabs.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'overview';
function notify(text) {
  clearTimeout(timeout);
  notice.textContent = text;
  timeout = setTimeout(() => {notice.textContent = '';}, 4200);
}
function fail(text) {
  if (panel.open) panel.querySelector('#panel-error').textContent = text;
  else notify(text);
}
function render() {
  if (state.scope.channel) ui.channel = state.scope.channel;
  for (const link of document.querySelectorAll('nav a')) {
    if (link.dataset.page === ui.page) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  document.querySelector('#plan-count').textContent = state.plans.length || (state.draft ? '1' : '');
  main.innerHTML = page(state, ui);
}

async function request(text, dashboardControl = true) {
  if (loading) return false;
  loading = true;
  main.setAttribute('aria-busy', 'true');
  try {
    const response = await fetch(base + (text ? '/message' : '/open'), {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: text ? JSON.stringify({text, revision: state.revision, dashboard_control: dashboardControl}) : undefined,
    });
    if (response.status === 409) {
      if (panel.open) panel.close();
      const fresh = await fetch(base + '/open', {method: 'POST'});
      if (!fresh.ok) throw new Error('Could not refresh this review.');
      state = await fresh.json();
      render();
      notify((await response.json()).detail);
      return false;
    }
    if (!response.ok) throw new Error(response.status === 422 ? 'Check the request and try again.' : 'Could not load this review. Check the local server and try again.');
    state = await response.json();
    render();
    return true;
  } catch (error) {
    if (!state) main.innerHTML = `<div class="empty"><p>${esc(error.message)}</p><button class="secondary" data-action="retry">Retry</button></div>`;
    else {render(); fail(error.message);}
    return false;
  } finally {
    loading = false;
    main.setAttribute('aria-busy', 'false');
  }
}

function selected() {
  const scope = {};
  for (const key of ['region', 'product', 'month', 'comparison', 'channel']) {
    const input = document.getElementById(key);
    if (input) scope[key] = input.value;
  }
  return scope;
}
async function run(scope) {
  if (scope.month <= scope.comparison) {
    scope.comparison = state.options.months.find(m => m < scope.month) || previous(scope.month);
  }
  const filters = Object.entries(scope).filter(([, value]) => value)
    .map(([key, value]) => `${key}="${value}"`).join(' ');
  const ok = await request('Review ' + filters);
  if (ok && state.response?.type === 'question') notify(state.response.message);
}

async function navigate() {
  ui.page = currentPage();
  if (panel.open) panel.close();
  if (!state) return;
  if (ui.page === 'campaigns' && !state.analysis?.campaigns && state.options.channels.length) {
    const channel = state.scope.channel || ui.channel || state.options.channels[0];
    await run({...defaultScope(state.options), ...state.scope, channel});
  } else if (ui.page === 'overview' && state.analysis?.campaigns) {
    const {region, product, month, comparison} = state.scope;
    await run({region, product, month, comparison});
  } else render();
}
async function ask(text) {
  if (!text.trim()) return fail('Enter a question.');
  if (!await request(text.trim(), false)) return;
  if (['draft', 'saved', 'plans', 'cancelled'].includes(state.response.type)) {
    panel.close();
    location.hash = 'plans';
    if (state.response.type === 'saved') notify(state.response.message);
    return;
  }
  if (state.response.type === 'analysis') {
    ui.page = state.analysis.campaigns ? 'campaigns' : 'overview';
    history.replaceState(null, '', '#' + ui.page);
    render();
  }
  if (panel.open) chatPanel(state);
}

async function handleAction(button) {
  const {action, value, key} = button.dataset;
  const index = Number(button.dataset.index);
  if (action === 'close') return panel.close();
  if (action === 'retry') return start();
  if (loading || !state) return;
  switch (action) {
    case 'playbook': return policyPanel(state);
    case 'workspace': return workspacePanel(state);
    case 'copy':
      await navigator.clipboard.writeText(location.href);
      panel.close();
      return notify('Review link copied.');
    case 'new':
      location.href = '/?review=' + crypto.randomUUID().replaceAll('-', '');
      return;
    case 'chat': return chatPanel(state);
    case 'ask': return ask(value);
    case 'metric': return metricPanel(state, key);
    case 'evidence': return evidencePanel(state, index);
    case 'export': return download(state, ui.page);
    case 'apply': return run(selected());
    case 'reset': {
      ui.dimension = 'region';
      ui.range = '6';
      ui.tab = 0;
      const scope = defaultScope(state.options);
      if (ui.page === 'campaigns') scope.channel = state.options.channels[0];
      return run(scope);
    }
    case 'group': return run({...selected(), [key]: value});
    case 'choose':
      ui.tab = 0;
      location.hash = 'overview';
      requestAnimationFrame(() => document.querySelector('#results')?.scrollIntoView());
      return;
    case 'details':
      panel.close();
      document.querySelector('#results').scrollIntoView();
      // Fall through to switch the results table.
    case 'tab':
      ui.tab = action === 'details' ? 1 : index;
      document.querySelector('#results').innerHTML = results(state.analysis, ui.tab);
      return;
    case 'create': return state.draft ? draftPanel(state) : planPanel(state, index);
    case 'draft': return draftPanel(state);
    case 'saved': return savedPanel(state.plans[index]);
    case 'discard':
    case 'confirm':
      if (await request(action === 'confirm' ? 'confirm save' : 'cancel')) {
        panel.close();
        notify(state.response.message);
        if (state.response.type === 'saved') location.hash = 'plans';
      }
  }
}

document.addEventListener('click', event => {
  const button = event.target.closest('[data-action]');
  if (button) handleAction(button).catch(error => fail(error.message));
});
document.addEventListener('change', event => {
  const input = event.target;
  if (!(input instanceof HTMLSelectElement) || !state) return;
  if (input.id === 'range') {
    ui.range = input.value;
    document.querySelector('#trend').innerHTML = trend(state.history, ui.range);
  } else if (input.id === 'dimension') {
    ui.dimension = input.value;
    document.querySelector('#breakdown').innerHTML = breakdown(state.analysis.items, ui.dimension);
  } else run(selected());
});
panel.addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.target, fields = new FormData(form);
  if (form.id === 'ask-form') return ask(fields.get('message'));
  const owner = fields.get('owner').trim();
  if (!owner) return fail('Enter the plan owner’s name.');
  if (await request(`save ${Number(form.dataset.index) + 1} | ${owner} | ${fields.get('date')}`)) {
    if (state.response.type === 'draft') draftPanel(state);
    else fail(state.response.message);
  }
});
panel.addEventListener('click', event => {
  if (event.target !== panel) return;
  const rect = panel.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) panel.close();
});
window.addEventListener('hashchange', navigate);
async function start() {
  ui.page = currentPage();
  if (await request()) await navigate();
}
start();
