import { Edit3 } from 'lucide-react'
import { Button, Drawer, Spinner } from '../../components/ui'
import { useSettings } from '../../context/SettingsContext'
import { formatShift } from '../../utils/formatters'

export function CollectionDetailDrawer({ open, onClose, detail, loading, isAdmin, onOpenCorrect }) {
  const { fmtDate, fmtDateTime, fmtLitres } = useSettings()

  return (
    <Drawer
      open={open}
      onClose={onClose}
      title={detail ? `Collection #${detail.id} — ${detail.centre_name}` : 'Collection Detail'}
      subtitle={detail ? `${fmtDate(detail.collection_date)} · ${formatShift(detail.shift)}` : ''}
    >
      {loading ? (
        <div className="flex justify-center py-12">
          <Spinner />
        </div>
      ) : detail ? (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs">
            <div>
              <p className="text-slate-500">Quantity</p>
              <p className="mt-0.5 text-lg font-bold text-slate-900 tabular-nums">
                {fmtLitres(detail.quantity_l)}
              </p>
            </div>
            <div>
              <p className="text-slate-500">Farmer Count</p>
              <p className="mt-0.5 text-lg font-bold text-slate-900 tabular-nums">
                {detail.farmer_count ?? '—'}
              </p>
            </div>
            <div>
              <p className="text-slate-500">Recorded By</p>
              <p className="mt-0.5 font-medium text-slate-800">{detail.recorded_by_name || '—'}</p>
            </div>
            <div>
              <p className="text-slate-500">Logged At</p>
              <p className="mt-0.5 font-medium text-slate-800">{fmtDateTime(detail.created_at)}</p>
            </div>
            {detail.notes && (
              <div className="col-span-2">
                <p className="text-slate-500">Notes</p>
                <p className="mt-0.5 text-slate-800">{detail.notes}</p>
              </div>
            )}
          </div>

          {isAdmin && (
            <div>
              <Button onClick={onOpenCorrect}>
                <Edit3 className="h-4 w-4" />
                Correct Entry
              </Button>
            </div>
          )}

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Correction History ({detail.corrections?.length ?? 0})
            </h4>
            {!detail.corrections?.length ? (
              <p className="mt-2 text-xs text-slate-500">No corrections have been made to this entry.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {detail.corrections.map((c) => (
                  <li key={c.id} className="rounded-lg border border-slate-200 p-3 text-xs">
                    <div className="flex items-center justify-between text-slate-500">
                      <strong className="text-slate-800">{c.corrected_by_name || 'Administrator'}</strong>
                      <span>{fmtDateTime(c.corrected_at)}</span>
                    </div>
                    <p className="mt-1 font-medium text-slate-900">
                      Volume: {fmtLitres(c.previous_quantity_l)} → {fmtLitres(c.new_quantity_l)}
                    </p>
                    <p className="mt-1 text-slate-600">Reason: {c.reason}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      ) : null}
    </Drawer>
  )
}
