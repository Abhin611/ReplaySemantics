import { Download } from 'lucide-react'
import Card from './Card'
import StatusBadge from './StatusBadge'
import { formatAttributionAmount, verdictDisplayLabel } from '../lib/attributionHelpers'

function downloadCsvText(text, filename) {
  const blob = new Blob([text], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

export default function CoalitionTable({ table, onDownloadCsv, downloading = false }) {
  if (!table) return null
  const rows = table.rows || []

  return (
    <Card className="!p-0 overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e2e6ea] px-5 py-4">
        <div>
          <h2 className="text-[14px] font-bold text-[#101828]">Coalition Table</h2>
          <p className="mt-0.5 text-[11.5px] text-[#5c6b7a]">
            {table.total_coalitions.toLocaleString()} subset{table.total_coalitions === 1 ? '' : 's'} ({table.valid_coalitions} valid, {table.blocked_coalitions} blocked).
            Values come from the real replay engine over all active nodes (synthetic benchmark units).
            {rows.length < table.total_coalitions && ` The first ${rows.length.toLocaleString()} are listed, smallest first; Export CSV has all of them.`}
          </p>
        </div>
        {onDownloadCsv && (
          <button
            type="button"
            disabled={downloading}
            onClick={() => onDownloadCsv(downloadCsvText)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e2e6ea] bg-white px-3 py-1.5 text-[12px] font-semibold text-[#101828] hover:bg-[#e6ebf0] disabled:opacity-50"
          >
            <Download size={13} />
            {downloading ? 'Exporting…' : 'Export CSV'}
          </button>
        )}
      </div>
      <div className="max-h-[420px] overflow-auto">
        <table className="w-full min-w-[680px] text-left text-[12.5px]">
          <thead className="sticky top-0 bg-white">
            <tr className="border-b border-[#e2e6ea] text-[10.5px] uppercase tracking-wide text-[#667585]">
              <th className="px-5 py-2.5 font-semibold">Coalition</th>
              <th className="px-3 py-2.5 font-semibold">Size</th>
              <th className="px-3 py-2.5 font-semibold">Verdict</th>
              <th className="px-3 py-2.5 text-right font-semibold">v(S)</th>
              <th className="px-3 py-2.5 text-right font-semibold">Δ vs ∅</th>
              <th className="px-3 py-2.5 font-semibold">Order / Reason</th>
            </tr>
          </thead>
          <tbody className="rs-rows font-mono text-[12px]">
            {rows.map((r) => (
              <tr key={r.coalition_id || '__empty__'} className="border-b border-[#eef1f4] last:border-0 hover:bg-[#f4f7fa]">
                <td className="px-5 py-2 font-semibold text-[#101828]">{r.label || (r.members?.length ? r.members.join(', ') : '∅')}</td>
                <td className="px-3 py-2 text-[#5c6b7a]">{r.size}</td>
                <td className="px-3 py-2 font-sans">
                  <StatusBadge status={verdictDisplayLabel(r.verdict)} />
                </td>
                <td className="px-3 py-2 text-right font-semibold text-[#101828]">
                  {r.valid ? formatAttributionAmount(r.value) : <span className="font-sans text-[11px] font-normal text-status-blocked">withheld</span>}
                </td>
                <td className="px-3 py-2 text-right text-[#5c6b7a]">
                  {r.valid ? formatAttributionAmount(r.improvement_vs_empty) : '—'}
                </td>
                <td className="px-3 py-2 font-sans text-[11.5px] text-[#5c6b7a]">
                  {r.valid
                    ? r.order_used?.length
                      ? <span className="font-mono">{r.order_used.join(' → ')}</span>
                      : 'empty set'
                    : r.blocked_reason || r.blocked_reason_code || 'BLOCKED'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}
