import { useMemo, useState } from 'react'
import { Check, CheckCircle2, Copy, Download, ShieldAlert } from 'lucide-react'
import Card from './Card'
import { buildDownloadFilename } from '../lib/attributionHelpers'

function downloadJson(obj, filename) {
  const text = JSON.stringify(obj, null, 2)
  const blob = new Blob([text], { type: 'application/json;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

const MAX_SHOWN = 200000 // characters; a case with many corrections has megabytes of evidence

export default function EvidenceViewer({ evidence, packet = null, onDownloadPacket = null }) {
  const [copied, setCopied] = useState(false)
  const [open, setOpen] = useState(false)
  const raw = useMemo(() => (open && evidence ? JSON.stringify(evidence, null, 2) : ''), [open, evidence])
  if (!evidence) return null
  const isValid = evidence.evidence_status === 'valid'
  const checks = evidence.validation?.checks || []
  const bm = evidence.benchmark || {}
  const pr = evidence.policy_resolution || {}

  const handleCopy = async () => {
    try {
      await navigator.clipboard?.writeText(JSON.stringify(evidence, null, 2))
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-[14px] font-bold text-[#101828]">Evidence Artifact</h2>
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wide ${
                isValid ? 'bg-status-passBg text-status-pass' : 'bg-status-blockedBg text-status-blocked'
              }`}
            >
              {isValid ? <CheckCircle2 size={12} /> : <ShieldAlert size={12} />}
              {evidence.evidence_status}
            </span>
          </div>
          <p className="mt-1 text-[11.5px] text-[#5c6b7a]">
            Schema v{evidence.schema_version} · deterministic canonical JSON · SHA-256:{' '}
            <span className="font-mono text-[#101828]">{evidence.evidence_sha256?.slice(0, 16)}…</span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleCopy}
            aria-label="Copy evidence JSON"
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e2e6ea] bg-white px-3 py-1.5 text-[12px] font-semibold text-[#101828] hover:bg-[#e6ebf0]"
          >
            {copied ? <Check size={13} className="text-status-pass" /> : <Copy size={13} />}
            {copied ? 'Copied' : 'Copy JSON'}
          </button>
          <button
            type="button"
            onClick={() => downloadJson(evidence, buildDownloadFilename('evidence', evidence.case_id, 'json'))}
            aria-label="Download evidence JSON"
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e2e6ea] bg-white px-3 py-1.5 text-[12px] font-semibold text-[#101828] hover:bg-[#e6ebf0]"
          >
            <Download size={13} /> Download JSON
          </button>
          {(packet || onDownloadPacket) && (
            <button
              type="button"
              aria-label="Download consolidated evidence packet"
              onClick={() => (onDownloadPacket ? onDownloadPacket(downloadJson) : downloadJson(packet, buildDownloadFilename('evidence-packet', evidence.case_id, 'json')))}
              className="inline-flex items-center gap-1.5 rounded-lg bg-navy-900 px-3 py-1.5 text-[12px] font-semibold text-white hover:bg-navy-800"
            >
              <Download size={13} /> Download Packet
            </button>
          )}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
        <div className="rounded-xl border border-[#e8ecf0] bg-[#f8fafc] p-3 text-[11.5px]">
          <div className="font-semibold uppercase tracking-wide text-[#667585]">Benchmark Snapshot</div>
          <div className="mt-1 text-[#101828]">Generator: <b className="font-mono">{bm.generator_version || '—'}</b></div>
          <div className="text-[#5c6b7a]">Oracle version: <span className="font-mono">{bm.oracle_version || 'none (see manifest)'}</span></div>
          {bm.hidden_truth_sha256 && (
            <div className="mt-0.5 truncate font-mono text-[10.5px] text-[#667585]" title={bm.hidden_truth_sha256}>
              Truth SHA: {bm.hidden_truth_sha256.slice(0, 16)}…
            </div>
          )}
        </div>
        <div className="rounded-xl border border-[#e8ecf0] bg-[#f8fafc] p-3 text-[11.5px]">
          <div className="font-semibold uppercase tracking-wide text-[#667585]">Policy Provenance</div>
          <div className="mt-1 font-mono font-semibold text-[#101828]">{pr.policy_version || '—'}</div>
          <div className="truncate font-mono text-[10.5px] text-[#667585]" title={pr.policy_fingerprint}>
            FP: {pr.policy_fingerprint?.slice(0, 16)}…
          </div>
          <div className="text-[#5c6b7a]">Applied rules: {pr.applied_rules?.length ? pr.applied_rules.join(', ') : 'none'}</div>
        </div>
        <div className="rounded-xl border border-[#e8ecf0] bg-[#f8fafc] p-3 text-[11.5px]">
          <div className="font-semibold uppercase tracking-wide text-[#667585]">Validation Checks</div>
          <ul className="mt-1 flex flex-col gap-0.5">
            {checks.map((c) => (
              <li key={c.name} className={c.passed ? 'text-status-pass' : 'text-status-blocked'}>
                {c.passed ? '✓' : '✗'} <span className="font-mono text-[11px]">{c.name}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <details className="mt-4" onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary className="cursor-pointer text-[12px] font-semibold text-[#344054] hover:text-[#101828]">
          Inspect raw canonical JSON
        </summary>
        <pre className="mt-2 max-h-[340px] overflow-auto rounded-xl border border-[#e2e6ea] bg-[#0f172a] p-3 font-mono text-[11px] leading-relaxed text-[#e2e8f0]">
          {raw.slice(0, MAX_SHOWN)}
        </pre>
        {raw.length > MAX_SHOWN && (
          <p className="mt-1 text-[11.5px] text-[#5c6b7a]">Only the start is shown here. Download JSON has the complete file.</p>
        )}
      </details>
    </Card>
  )
}
