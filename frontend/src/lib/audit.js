// The audit log as a CSV file. A cell that a spreadsheet would run as a formula is kept as plain text.
const cell = (x) => {
  const s = String(x ?? '')
  return `"${(/^[=+\-@\t\r]/.test(s) ? `'${s}` : s).replace(/"/g, '""')}"`
}

export function auditCsv(rows, names) {
  const head = ['time_utc', 'event', 'details', 'case_id', 'event_log']
  return [head, ...rows.map((r) => [r.created_at, names[r.event] ?? r.event, r.detail, r.case_id, r.log_label])]
    .map((r) => r.map(cell).join(',')).join('\r\n') + '\r\n'
}
