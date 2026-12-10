import { useEffect, useState } from 'react'
import { Badge, Drawer, ErrorState, Spinner, Table } from '../../components/ui'
import { useSettings } from '../../context/SettingsContext'
import { forecastsService } from '../../services/forecastsService'
import { extractApiError } from '../../utils/errors'
import { formatMethod, formatShift } from '../../utils/formatters'

export function ForecastDetailDrawer({ forecastId, onClose }) {
  const { fmtDate, fmtDateTime, fmtLitres } = useSettings()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [forecast, setForecast] = useState(null)

  useEffect(() => {
    if (!forecastId) {
      setForecast(null)
      return
    }
    setLoading(true)
    setError(null)
    forecastsService
      .getForecast(forecastId)
      .then((res) => setForecast(res))
      .catch((err) => setError(extractApiError(err)))
      .finally(() => setLoading(false))
  }, [forecastId])

  const observations = forecast?.observations || forecast?.details?.observations || []
  const methodExplanation = forecast?.method_explanation || forecast?.details?.method_explanation
  const explanation = forecast?.explanation
  const factors = forecast?.details?.factors || []
  const warnings = forecast?.warnings || forecast?.details?.warnings || []

  return (
    <Drawer
      open={Boolean(forecastId)}
      onClose={onClose}
      title={forecast ? `${forecast.centre_name} — ${fmtDate(forecast.target_date)}` : 'Forecast Details'}
      subtitle={forecast ? `${formatShift(forecast.shift)} · ${formatMethod(forecast.model_name)}` : ''}
      width="xl"
    >
      {loading ? (
        <div className="flex justify-center py-12">
          <Spinner />
        </div>
      ) : error ? (
        <ErrorState error={error} />
      ) : forecast ? (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs sm:grid-cols-3">
            <div>
              <p className="text-slate-500">Predicted Volume</p>
              <p className="mt-0.5 text-lg font-bold text-slate-900 tabular-nums">
                {fmtLitres(forecast.predicted_litres)}
              </p>
            </div>
            <div>
              <p className="text-slate-500">Prediction Interval</p>
              <p className="mt-0.5 font-semibold text-slate-800 tabular-nums">
                {forecast.lower_bound != null && forecast.upper_bound != null
                  ? `${fmtLitres(forecast.lower_bound)} – ${fmtLitres(forecast.upper_bound)}`
                  : '—'}
              </p>
            </div>
            <div>
              <p className="text-slate-500">Actual Recorded</p>
              <p className="mt-0.5 font-semibold text-slate-800 tabular-nums">
                {forecast.actual_litres != null ? fmtLitres(forecast.actual_litres) : 'Pending'}
              </p>
            </div>
            <div>
              <p className="text-slate-500">Data Sufficiency</p>
              <p className="mt-0.5 font-medium text-slate-800">
                {forecast.data_sufficiency} ({forecast.observations_used} obs)
              </p>
            </div>
            <div>
              <p className="text-slate-500">Historical Avg / Std Dev</p>
              <p className="mt-0.5 font-medium text-slate-800 tabular-nums">
                {fmtLitres(forecast.historical_average)} / {fmtLitres(forecast.std_dev)}
              </p>
            </div>
            <div>
              <p className="text-slate-500">Generated At</p>
              <p className="mt-0.5 font-medium text-slate-800">{fmtDateTime(forecast.generated_at)}</p>
            </div>
          </div>

          {forecast.is_fallback && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <strong>Fallback method applied:</strong> Limited historical observations required falling back to a simpler baseline.
            </div>
          )}

          {warnings.length > 0 && (
            <div className="space-y-1.5 rounded-lg border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-900">
              <p className="font-semibold">Model Warnings</p>
              <ul className="list-disc pl-4 space-y-1">
                {warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          {explanation && (
            <div className="rounded-lg border border-[#159B91]/30 bg-teal-50/50 p-3.5 text-xs text-slate-800">
              <h4 className="font-semibold uppercase tracking-wider text-[#143A2F]">
                Operational Explanation & Drivers
              </h4>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-700">{explanation}</p>
              {factors.length > 0 && (
                <ul className="mt-2.5 space-y-1 border-t border-teal-200/60 pt-2 text-xs text-slate-600">
                  {factors.map((f, idx) => (
                    <li key={idx} className="flex items-center justify-between gap-2">
                      <span>{f.label || f.factor}</span>
                      <span className="font-semibold text-slate-800 tabular-nums">
                        {f.adjustment_pct != null ? `${f.adjustment_pct >= 0 ? '+' : ''}${f.adjustment_pct}%` : f.value}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {methodExplanation && (
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Method Explanation
              </h4>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-700">{methodExplanation}</p>
            </div>
          )}

          <div>
            <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
              Historical Observations Used ({observations.length})
            </h4>
            {observations.length === 0 ? (
              <p className="text-xs text-slate-500">No observation breakdown returned for this forecast.</p>
            ) : (
              <Table
                columns={[
                  { key: 'date', label: 'Date', render: (o) => fmtDate(o.date) },
                  { key: 'weekday', label: 'Day', render: (o) => o.weekday || '—' },
                  {
                    key: 'quantity_l',
                    label: 'Volume',
                    align: 'right',
                    render: (o) => fmtLitres(o.quantity_l ?? o.value),
                  },
                  {
                    key: 'status',
                    label: 'Status',
                    render: (o) =>
                      o.outlier || o.excluded ? (
                        <Badge tone="amber">{o.excluded ? 'Excluded' : 'Outlier'}</Badge>
                      ) : (
                        <Badge tone="green">Included</Badge>
                      ),
                  },
                ]}
                rows={observations}
                rowKey={(o, idx) => `${o.date}-${idx}`}
              />
            )}
          </div>
        </div>
      ) : null}
    </Drawer>
  )
}
