import { compact, esc, icon, month, number, percent, select } from './ui.js';

// Keep each curve between adjacent observations, including local extrema.
function curve(points) {
  const slopes = points.slice(1).map(([x, y], i) => (y - points[i][1]) / (x - points[i][0]));
  const tangent = i => {
    if (!i) return slopes[0];
    if (i === slopes.length) return slopes.at(-1);
    const a = slopes[i - 1], b = slopes[i];
    return a * b <= 0 ? 0 : 2 * a * b / (a + b);
  };
  return points.slice(1).reduce((path, [x, y], i) => {
    const [x0, y0] = points[i], dx = (x - x0) / 3;
    return path + ` C${x0 + dx} ${y0 + dx * tangent(i)},${x - dx} ${y - dx * tangent(i + 1)},${x} ${y}`;
  }, 'M' + points[0].join(' '));
}

function series(values, x, y, bottom, color, fillId, dashed = false) {
  const groups = [[]];
  values.forEach((v, i) => {
    if (v == null) groups.push([]);
    else groups.at(-1).push([x(i), y(v)]);
  });
  return groups.filter(points => points.length).map(points => {
    const path = curve(points);
    const area = fillId ? `<path d="${path} L${points.at(-1)[0]} ${bottom} L${points[0][0]} ${bottom} Z"
      fill="url(#${fillId})"/>` : '';
    return area + `<path d="${path}" fill="none" stroke="${color}" vector-effect="non-scaling-stroke"
      stroke-linecap="round" stroke-width="${dashed ? 2.2 : bottom === 40 ? 2 : 3}"
      ${dashed ? 'stroke-dasharray="6 6"' : ''}/>`;
  }).join('');
}
const gradient = (id, color) => `<defs><linearGradient id="${id}" x1="0%" y1="0%" x2="0%" y2="100%">
  <stop stop-color="${color}" stop-opacity=".19"/><stop offset="1" stop-color="${color}" stop-opacity=".015"/>
</linearGradient></defs>`;

function sparkline(data, id, color) {
  const valid = data.filter(v => v != null);
  if (valid.length < 2) return '';
  const min = Math.min(...valid), max = Math.max(...valid);
  const y = v => min === max ? 18 : 33 - 28 * (v - min) / (max - min);
  return `<svg viewBox="0 0 92 40" preserveAspectRatio="none" class="sparkline" aria-hidden="true">
    ${gradient(id, color)}${series(data, i => i * 92 / (data.length - 1), y, 40, color, id)}</svg>`;
}

function delta(value, unit, invert = false) {
  if (value == null) return '';
  const change = +value.toFixed(2);
  if (!change) return `<span class="badge">0${unit}</span>`;
  return `<span class="badge ${(change > 0) !== invert ? 'positive' : 'negative'}">
    <span class="sr-only">${change > 0 ? 'Up' : 'Down'} </span>${icon(change > 0 ? 'up' : 'down', 14)}${Math.abs(change).toFixed(2)}${unit}</span>`;
}

export function kpis({total, comparison, history, scope}) {
  const metrics = [
    ['revenue', 'Total revenue', 'revenue', '#3367f4'],
    ['target_achievement', 'Target achievement', 'target', '#8755e8'],
    ['gross_margin', 'Gross margin', 'percent', '#0aa789'],
    ['return_rate', 'Return rate', 'returns', '#f18b38'],
  ];
  return `<section class="kpis" aria-label="Key performance metrics">${metrics.map(([key, name, symbol, color]) => {
    const revenue = key === 'revenue';
    const read = record => revenue ? record?.values?.revenue : record?.[key];
    const value = read(total), prior = read(comparison);
    const change = revenue ? total.growth : value == null || prior == null ? null : value - prior;
    const label = value == null ? 'View data gaps' : change == null ? 'No comparison' : 'vs ' + month(scope.comparison);
    return `<button class="card kpi" data-action="metric" data-key="${key}" style="--accent:${color}">
      <span class="kpi-label"><span class="symbol">${icon(symbol, 18)}</span>${name}</span>
      <span class="kpi-number ${value == null ? 'na' : ''}">${revenue ? number(value) : percent(value)}</span>
      ${value == null ? '' : sparkline(history.map(read), 'spark-' + key, color)}
      <span class="kpi-change">${delta(change, revenue ? '%' : ' pp', key === 'return_rate')}${label}</span>
    </button>`;
  }).join('')}</section>`;
}

function scale(valid) {
  const low = Math.min(...valid), high = Math.max(...valid);
  const raw = (high - low || Math.max(high * .2, 4)) / 4;
  const base = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map(m => m * base).find(n => n >= raw);
  let floor = Math.max(0, Math.floor((low - step * .25) / step) * step);
  if (high === low) floor = Math.max(0, Math.floor(low / step) * step - 2 * step);
  const ticks = Math.max(4, Math.ceil((high - floor + step * .2) / step));
  return {floor, ticks, step, ceiling: floor + step * ticks};
}

export function trend(history, range) {
  const data = history.slice(-range);
  const revenue = data.map(d => d.values?.revenue);
  const targets = data.map(d => d.values?.target_revenue);
  const valid = revenue.concat(targets).filter(v => v != null);
  const head = `<div class="card-title"><h2>Revenue vs target</h2>
    ${select('range', 'Chart period', ['6', '3'], range, null, n => 'Last ' + n + ' months')}</div>
    <div class="legend"><span><b></b>Revenue</span><span><b class="dashed"></b>Target</span></div>`;
  if (!valid.length) return head + '<p class="empty">No revenue or target data for these months.</p>';
  const {floor, step, ticks, ceiling} = scale(valid);
  const x = i => data.length === 1 ? .5 : i / (data.length - 1);
  const y = v => (ceiling - v) / (ceiling - floor);
  const lines = Array.from({length: ticks + 1}, (_, i) => {
    const value = ceiling - i * step;
    const label = step >= 10000 && ceiling >= 1e6 ? +(value / 1e6).toFixed(3) + 'M' :
      step >= 1000 ? +(value / 1000).toFixed(2) + 'K' : number(+value.toFixed(2));
    return `<div class="gridline" style="top:${i / ticks * 100}%"><span>${label}</span></div>`;
  }).join('');
  const line = (v, color, id) => series(v, i => x(i) * 600, n => y(n) * 200, 200, color, id, !id);
  const points = data.map((d, i) => {
    const label = month(d.month);
    const amount = number(revenue[i]), goal = number(targets[i]);
    return `<div class="observation" style="left:${x(i) * 100}%">
      ${[revenue[i], targets[i]].map((v, j) => v == null ? '' :
        `<span class="point ${j ? 'target' : ''}" style="top:${100 * y(v)}%"></span>`).join('')}
      <span class="x-label">${label.split(' ')[0]}</span>
      <button class="hit" aria-label="${label}, revenue ${amount}, target ${goal}"></button>
      <span class="tooltip ${x(i) < .3 ? 'first' : x(i) > .7 ? 'last' : ''}">
        <strong>${label}</strong><span>Revenue <b>${amount}</b></span><span>Target <b>${goal}</b></span>
      </span></div>`;
  }).join('');
  return head + `<div class="plot" style="--count:${data.length}">${lines}
    <svg viewBox="0 0 600 200" preserveAspectRatio="none" aria-hidden="true">
      ${gradient('area', '#376bfa')}${line(revenue, '#3265f5', 'area')}${line(targets, '#f6a43a')}
    </svg>${points}</div>`;
}

const colors = ['#3968f6', '#18b7a0', '#9466ef', '#ffad45', '#ed698a', '#587494'];
export function breakdown(items, dimension) {
  const sums = new Map();
  for (const item of items) {
    const group = item[dimension];
    if (item.values.revenue == null) return '<h2>Revenue breakdown</h2><p class="empty">Incomplete revenue. Review the data gaps below.</p>';
    sums.set(group, (sums.get(group) ?? 0) + item.values.revenue);
  }
  const groups = [...sums].sort((a, b) => b[1] - a[1]);
  const total = groups.reduce((n, [,value]) => n + value, 0);
  const head = `<div class="card-title"><h2>Revenue split</h2>
    ${select('dimension', 'Group revenue by', ['region', 'product'], dimension, null, key => 'By ' + key)}</div>`;
  if (!total) return head + '<p class="empty">No revenue for this selection.</p>';
  let offset = 0;
  const segments = groups.map(([, value], i) => {
    const share = value * 100 / total, gap = groups.length === 1 ? 0 : Math.min(share * .15, .6);
    const circle = `<circle cx="60" cy="60" r="50" pathLength="100" fill="none" stroke-width="17"
      stroke="${colors[i % colors.length]}" stroke-dasharray="${share - gap} ${100 - share + gap}"
      stroke-dashoffset="${-offset}" transform="rotate(-90 60 60)"/>`;
    offset += share;
    return circle;
  }).join('');
  return head + `<div class="distribution">
    <div class="ring" aria-label="Total revenue ${number(total)}">
      <svg viewBox="0 0 120 120" aria-hidden="true">${segments}</svg>
      <div><span>Total</span><strong>${compact(total)}</strong></div>
    </div>
    <div class="shares">${groups.map(([key, value], i) =>
      `<button data-action="group" data-key="${dimension}" data-value="${esc(key)}" title="Filter to ${esc(key)}">
        <span><b style="background:${colors[i % colors.length]}"></b>${esc(key)}</span>
        <strong>${(value / total * 100).toFixed(1)}%</strong><small>${number(value)}</small>
      </button>`).join('')}</div>
  </div>`;
}
