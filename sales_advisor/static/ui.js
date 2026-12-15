const paths = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.4"/><rect x="14" y="3" width="7" height="7" rx="1.4"/><rect x="3" y="14" width="7" height="7" rx="1.4"/><rect x="14" y="14" width="7" height="7" rx="1.4"/>',
  megaphone: '<path d="M4 9h4l12-5v16L8 15H4a2 2 0 0 1-2-2v-2a2 2 0 0 1 2-2ZM8 9v6m-3 0 2 6h4l-2-5.5M22 10v4"/>',
  clipboard: '<rect x="8" y="2" width="8" height="5" rx="2"/><path d="M8 4H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-2M8 14l3 3 5-6"/>',
  book: '<path d="M12 6C9 4 6 3.5 2 4.5v14c4-1 7-.5 10 1.5 3-2 6-2.5 10-1.5v-14C18 3.5 15 4 12 6Zm0 0v14"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
  spark: '<path d="m10 3 1.9 6.1L18 11l-6.1 1.9L10 19l-1.9-6.1L2 11l6.1-1.9L10 3Zm9-2v5m-2.5-2.5h5M19 16v6m-3-3h6"/>',
  globe: '<circle cx="12" cy="12" r="9.5"/><path d="M2.5 12h19M12 2.5c6 5 6 14 0 19-6-5-6-14 0-19Z"/>',
  box: '<path d="m12 2 9 5v10l-9 5-9-5V7Zm0 20V12l9-5M3 7l9 5M7.5 4.5l9 5"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  reset: '<path d="M3.5 10a8.5 8.5 0 1 1 .8 7M3 4v6h6"/>',
  revenue: '<rect x="2" y="5" width="20" height="14" rx="2"/><circle cx="12" cy="12" r="3"/><path d="M5 12h.2m13.6 0h.2"/>',
  target: '<circle cx="12" cy="12" r="9.5"/><circle cx="12" cy="12" r="5.5"/><circle cx="12" cy="12" r="1.3"/>',
  percent: '<path d="M5 19 19 5"/><circle cx="7" cy="7" r="3"/><circle cx="17" cy="17" r="3"/>',
  returns: '<path d="m8 4-6 6 6 6M2 10h12a7 7 0 0 1 7 7v3"/>',
  up: '<path d="m5 17 13-13m-10 0h10v10"/>',
  down: '<path d="m5 5 13 13m-10 0h10V8"/>',
  info: '<circle cx="12" cy="12" r="9.5"/><path d="M12 11v5m0-9v.5"/>',
  alert: '<path d="M10.3 4a2 2 0 0 1 3.4 0l8 14a2 2 0 0 1-1.7 3H4a2 2 0 0 1-1.7-3.1ZM12 9v5m0 3v.2"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  plus: '<path d="M12 4v16M4 12h16"/>',
  db: '<ellipse cx="12" cy="5" rx="8.5" ry="3"/><path d="M3.5 5v14c0 4 17 4 17 0V5m-17 7c0 4 17 4 17 0"/>',
  copy: '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M15 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h3"/>',
  check: '<path d="m4 12 5 5L20 6"/>',
};

export const icon = (name, size = 18) =>
  `<svg class="icon" aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">${paths[name]}</svg>`;
export const esc = value => String(value ?? '').replace(/[&<>"']/g, char =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[char]));
export const number = value => value == null ? 'Unavailable' : value.toLocaleString('en-US');
export const percent = value => value == null ? 'Unavailable' : value.toFixed(2) + '%';
export const title = text => text[0].toUpperCase() + text.slice(1);
export const compact = value => value >= 1e6 ? +(value / 1e6).toFixed(2) + 'M'
  : value >= 1000 ? +(value / 1000).toFixed(1) + 'K' : number(value);
export const month = (value, length = 'short') => {
  if (!value) return '';
  return new Date(value + '-01T00:00:00Z').toLocaleDateString('en-US', {
    month: length, year: 'numeric', timeZone: 'UTC'
  });
};
export const scopeLabel = s => [s.region === 'all' ? 'All regions' : s.region,
  s.product === 'all' ? 'All products' : s.product, month(s.month), month(s.comparison) && 'vs ' + month(s.comparison),
  s.channel].filter(Boolean).map(esc).join(' · ');

export function select(key, label, values, value, symbol, format = v => v) {
  return `<label class="select ${symbol ? '' : 'small-select'}">
    ${symbol ? icon(symbol, 17) : ''}
    <select id="${key}" aria-label="${label}">${values.map(v =>
      `<option value="${esc(v)}" ${v === value ? 'selected' : ''}>${esc(format(v))}</option>`).join('')}</select>
    ${icon('chevron', 15)}
  </label>`;
}
