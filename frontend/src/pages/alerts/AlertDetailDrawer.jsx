import { Check, CheckCheck } from 'lucide-react'
import {
  AlertStatusBadge,
  Button,
  Drawer,
  FormField,
  SeverityBadge,
  Spinner,
  Textarea,
} from '../../components/ui'
import { useSettings } from '../../context/SettingsContext'
import { formatPercent } from '../../utils/formatters'

export function AlertDetailDrawer({
  open,
  onClose,
  detail,
  loading,
  isAdmin,
  actionNote,
  onActionNoteChange,
  updatingStatus,
  onUpdateStatus,
}) {
  const { fmtDateTime, fmtLitres } = useSettings()

  return (
    <Drawer
      open={open}
      onClose={onClose}
      title={detail ? detail.title : 'Alert Detail'}
      subtitle={detail ? `${detail.centre_name} (${detail.centre_code})` : ''}
    >
      {loading ? (
        <div className="flex justify-center py-12">
          <Spinner />
        </div>
      ) : detail ? (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-2">
            <SeverityBadge severity={detail.severity} />
            <AlertStatusBadge status={detail.status} />
            <span className="text-xs text-slate-500">
              Occurrences: <strong>{detail.occurrence_count}</strong>
            </span>
          </div>

          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-800 space-y-2">
            <p className="leading-relaxed">{detail.message}</p>
            {detail.recommendation && (
              <div className="rounded-lg border border-[#B2E5DF] bg-[#EFFAF9] p-3 text-xs text-[#0F766E]">
                <strong className="block font-semibold">Recommended Action</strong>
                <p className="mt-0.5">{detail.recommendation}</p>
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 gap-4 text-xs">
            <div>
              <span className="text-slate-500">Expected Milk</span>
              <p className="font-semibold text-slate-900">{fmtLitres(detail.expected_milk_l)}</p>
            </div>
            <div>
              <span className="text-slate-500">Available Capacity</span>
              <p className="font-semibold text-slate-900">{fmtLitres(detail.available_capacity_l)}</p>
            </div>
            <div>
              <span className="text-slate-500">Projected Excess</span>
              <p className="font-semibold text-[#DC5353]">{fmtLitres(detail.excess_l)}</p>
            </div>
            <div>
              <span className="text-slate-500">Utilization</span>
              <p className="font-semibold text-slate-900">{formatPercent(detail.utilization_pct)}</p>
            </div>
          </div>

          {(detail.acknowledged_at || detail.resolved_at) && (
            <div className="space-y-2 border-t border-slate-200 pt-4 text-xs text-slate-600">
              {detail.acknowledged_at && (
                <p>
                  Acknowledged by <strong>{detail.acknowledged_by_name}</strong> at{' '}
                  {fmtDateTime(detail.acknowledged_at)}
                </p>
              )}
              {detail.resolved_at && (
                <p>
                  Resolved by <strong>{detail.resolved_by_name}</strong> at{' '}
                  {fmtDateTime(detail.resolved_at)}
                </p>
              )}
              {detail.resolution_note && (
                <p className="rounded bg-slate-100 p-2.5 text-slate-800">
                  Note: {detail.resolution_note}
                </p>
              )}
            </div>
          )}

          {isAdmin && detail.status !== 'RESOLVED' && (
            <div className="space-y-3 border-t border-slate-200 pt-4">
              <FormField label="Resolution / Action Note (optional)" htmlFor="alert-note">
                <Textarea
                  id="alert-note"
                  rows={2}
                  placeholder="Record mitigation steps taken (e.g. tanker rerouted to South Unit)..."
                  value={actionNote}
                  onChange={(e) => onActionNoteChange(e.target.value)}
                />
              </FormField>

              <div className="flex flex-wrap gap-2.5">
                {detail.status === 'OPEN' && (
                  <Button
                    variant="outline"
                    loading={updatingStatus}
                    onClick={() => onUpdateStatus('ACKNOWLEDGED')}
                  >
                    <Check className="h-4 w-4" />
                    Acknowledge
                  </Button>
                )}
                <Button
                  loading={updatingStatus}
                  onClick={() => onUpdateStatus('RESOLVED')}
                >
                  <CheckCheck className="h-4 w-4" />
                  Mark Resolved
                </Button>
              </div>
            </div>
          )}
        </div>
      ) : null}
    </Drawer>
  )
}
