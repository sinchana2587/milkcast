import { useEffect, useState } from 'react'
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Drawer, ErrorState, Spinner, Table } from '../../components/ui'
import { useSettings } from '../../context/SettingsContext'
import { capacityService } from '../../services/capacityService'
import { extractApiError } from '../../utils/errors'

export function CapacityHistoryDrawer({ centre, onClose }) {
  const { fmtDate, fmtDateTime, fmtLitres } = useSettings()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [history, setHistory] = useState(null)

  useEffect(() => {
    if (!centre) {
      setHistory(null)
      return
    }
    setLoading(true)
    setError(null)
    capacityService
      .getHistory(centre.centre_id)
      .then((res) => setHistory(res))
      .catch((err) => setError(extractApiError(err)))
      .finally(() => setLoading(false))
  }, [centre])

  return (
    <Drawer
      open={Boolean(centre)}
      onClose={onClose}
      title={centre ? `${centre.centre_name} — Capacity History` : 'Capacity History'}
      subtitle={centre?.centre_code}
      width="xl"
    >
      {loading ? (
        <div className="flex justify-center py-12">
          <Spinner />
        </div>
      ) : error ? (
        <ErrorState error={error} />
      ) : history ? (
        <div className="space-y-6">
          {history.trend?.length > 0 && (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart
                  data={history.trend.map((t) => ({
                    label: fmtDate(t.date),
                    available_capacity_l: t.available_capacity_l,
                    predicted_milk_l: t.predicted_milk_l,
                    actual_milk_l: t.actual_milk_l,
                  }))}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                  <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                  <Tooltip formatter={(v, n) => [fmtLitres(v), n]} />
                  <Legend wrapperStyle={{ fontSize: '12px' }} />
                  <Bar dataKey="available_capacity_l" name="Available Capacity" fill="#159B91" fillOpacity={0.35} />
                  <Line type="monotone" dataKey="predicted_milk_l" name="Predicted Milk" stroke="#D69A28" strokeWidth={2} />
                  <Line type="monotone" dataKey="actual_milk_l" name="Actual Milk" stroke="#14283D" strokeWidth={2} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}

          <div>
            <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
              Recorded Snapshots ({history.items?.length ?? 0})
            </h4>
            <Table
              rows={history.items || []}
              emptyMessage="No snapshots recorded."
              columns={[
                { key: 'snapshot_time', label: 'Time', render: (r) => fmtDateTime(r.snapshot_time) },
                { key: 'occupied_capacity_l', label: 'Occupied', align: 'right', render: (r) => fmtLitres(r.occupied_capacity_l) },
                { key: 'unavailable_capacity_l', label: 'Unavail.', align: 'right', render: (r) => fmtLitres(r.unavailable_capacity_l) },
                { key: 'available_capacity_l', label: 'Available', align: 'right', render: (r) => <strong>{fmtLitres(r.available_capacity_l)}</strong> },
                { key: 'recorded_by_name', label: 'By', render: (r) => r.recorded_by_name || '—' },
              ]}
            />
          </div>
        </div>
      ) : null}
    </Drawer>
  )
}
