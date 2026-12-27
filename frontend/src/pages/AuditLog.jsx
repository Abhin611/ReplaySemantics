import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { Download } from 'lucide-react'
import Card from '../components/Card'
import RefreshButton from '../components/RefreshButton'
import { EmptyState, ErrorState, LoadingState } from '../components/StatusStates'
import { useApi } from '../lib/useApi'
import { getAudit } from '../lib/api'
import { formatDateTime } from '../lib/format'
import { auditCsv } from '../lib/audit'

const TONE = {
  RUN_SAVED: 'bg-teal-500/10 text-teal-700',
  HISTORY_DELETED: 'bg-status-blockedBg text-status-blocked',
  NAME_CHANGED: 'bg-status-orderedBg text-status-ordered',
}
const QUIET = 'bg-[#eef1f4] text-[#5c6b7a]'

// Everything this account did that was saved or changed on the server. It only grows: deleting runs from History adds a line.
export default function AuditLog() {
  const { data, loading, error, refetch } = useApi(useCallback(() => getAudit(), []))
  const [event, setEvent] = useState('ALL')
  if (loading && !data) return <LoadingState label="Loading the audit log…" />
  if (error) return <ErrorState error={error} onRetry={refetch} />

  const names = data.events
  const rows = data.rows.filter((r) => event === 'ALL' || r.event === event)
  const download = () => {
    const url = URL.createObjectURL(new Blob([auditCsv(rows, names)], { type: 'text/csv;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = 'replaysemantics-audit-log.csv'
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="rs-stagger flex w-full max-w-5xl flex-col gap-4">
      <Card>
        <p className="max-w-[75ch] text-[13px] leading-relaxed text-[#5c6b7a]">
          What your account loaded, ran, changed and deleted. Lines cannot be edited or removed here: deleting a run from{' '}
          <Link to="/history" className="font-semibold text-teal-600 hover:underline">History</Link> adds a line instead.
          Other users cannot see your log.
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-2 text-[12.5px] font-semibold text-[#5c6b7a]">
            Show
            <select value={event} onChange={(e) => setEvent(e.target.value)} data-testid="audit-filter"
              className="rounded-lg border border-[#d5dbe1] bg-white px-2.5 py-1.5 text-[12.5px] text-[#101828]">
              <option value="ALL">Everything</option>
              {Object.entries(names).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </select>
          </label>
          <button type="button" onClick={download} disabled={!rows.length}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#d5dbe1] px-3 py-1.5 text-[12.5px] font-semibold text-[#101828] hover:bg-[#e6ebf0] disabled:opacity-50">
            <Download size={13} /> Export CSV
          </button>
          <RefreshButton onClick={refetch} busy={loading} title="Read the audit log again" />
          <span className="ml-auto text-[12px] text-[#667585]" data-testid="audit-count">
            {data.total > data.rows.length ? `Newest ${data.rows.length} of ${data.total} lines` : `${data.total} line${data.total === 1 ? '' : 's'}`}
          </span>
        </div>
      </Card>

      {rows.length === 0 ? (
        <EmptyState label={event === 'ALL' ? 'Nothing recorded yet. Load an event log or run a case and it appears here.' : 'No lines of this kind yet.'} />
      ) : (
        <Card className="!p-0 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-[#e2e6ea] text-[11px] uppercase tracking-wide text-[#667585]">
                  <th className="px-5 py-3 font-semibold">Time</th>
                  <th className="px-5 py-3 font-semibold">What happened</th>
                  <th className="px-5 py-3 font-semibold">Details</th>
                  <th className="px-5 py-3 font-semibold">Event log</th>
                </tr>
              </thead>
              <tbody className="rs-rows">
                {rows.map((r) => (
                  <tr key={r.id} data-testid="audit-row" className="border-b border-[#eef1f4] align-top last:border-0 hover:bg-[#edf1f5]">
                    <td className="whitespace-nowrap px-5 py-3 text-[#5c6b7a]">{formatDateTime(r.created_at)}</td>
                    <td className="whitespace-nowrap px-5 py-3">
                      <span className={`rounded-full px-2.5 py-1 text-[11.5px] font-semibold ${TONE[r.event] ?? QUIET}`}>{names[r.event] ?? r.event}</span>
                    </td>
                    <td className="px-5 py-3 text-[#101828]">{r.detail}</td>
                    <td className="px-5 py-3 text-[#5c6b7a]">{r.log_label ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
