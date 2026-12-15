function csvCell(value) {
  const text = String(value ?? '');
  const safe = typeof value === 'string' && /^[\s]*[=+@-]/.test(value) ? "'" + text : text;
  return '"' + safe.replaceAll('"', '""') + '"';
}

export function download(state, page) {
  const {analysis, scope, plans} = state;
  let rows;
  if (page === 'plans') {
    const fields = ['id', 'created_at', 'month', 'comparison', 'region', 'product', 'channel', 'issue',
      'metric', 'value', 'limit', 'action', 'owner', 'review_date', 'source'];
    rows = [[...fields, 'supporting_values', 'evidence'], ...plans.map(plan =>
      [...fields.map(key => plan[key]), JSON.stringify(plan.supporting_values), Object.values(plan.evidence).flat().join(' | ')])];
  } else if (page === 'campaigns') {
    rows = [['region', 'product', 'channel', 'month', 'units', 'revenue', 'sources'], ...analysis.campaigns.rows.flatMap(entry =>
      Object.entries(entry.periods).map(([period, v]) => [entry.region, entry.product, entry.channel, period,
        v.campaign_units, v.campaign_revenue, v.sources.join(' | ')]))];
  } else {
    rows = [['region', 'product', 'month', 'comparison', 'revenue', 'target_revenue', 'prior_revenue', 'units',
      'returns', 'unit_cost', 'target_achievement_pct', 'growth_pct', 'gross_margin_pct', 'return_rate_pct',
      'gaps', 'issues', 'sources'], ...analysis.items.map(i =>
      [i.region, i.product, scope.month, scope.comparison, i.values.revenue, i.values.target_revenue, i.values.prior_revenue,
        i.values.units, i.values.returns, i.unit_cost, i.target_achievement, i.growth, i.gross_margin, i.return_rate,
        i.gaps.join(' | '), Object.keys(i.checks).filter(k => i.checks[k].status === 'flagged').join(' | '),
        Object.values(i.sources).flat().join(' | ')])];
  }
  const csv = rows.map(row => row.map(csvCell).join(',')).join('\r\n');
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob(['\ufeff', csv], {type: 'text/csv;charset=utf-8'}));
  link.download = page === 'plans' ? 'action-plans.csv' : `sales-${page}-${scope.month}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
