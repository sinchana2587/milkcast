import { Activity, TrendingUp } from 'lucide-react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  Card,
  CardBody,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  KpiCard,
  Select,
  Table,
} from '../../components/ui'
import { useSettings } from '../../context/SettingsContext'
import { formatMethod, formatPercent } from '../../utils/formatters'

export function ForecastAccuracyTab({
  centres,
  centreId,
  onCentreChange,
  perfDays,
  onPerfDaysChange,
  perfData,
  evalData,
  loadingPerf,
  perfError,
  onRetry,
}) {
  const { fmtDate, fmtDateTime, fmtLitres } = useSettings()

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Select
            aria-label="Evaluation window"
            value={perfDays}
            onChange={(e) => onPerfDaysChange(Number(e.target.value))}
            className="w-40"
          >
            <option value={14}>Last 14 days</option>
            <option value={30}>Last 30 days</option>
            <option value={60}>Last 60 days</option>
          </Select>
          <Select
            aria-label="Filter accuracy by centre"
            value={centreId}
            onChange={(e) => onCentreChange(e.target.value)}
            className="w-56"
          >
            <option value="">All centres</option>
            {centres.map((c) => (
              <option key={c.id} value={c.id}>
                {c.centre_code} — {c.name}
              </option>
            ))}
          </Select>
        </div>
      </div>

      {perfError ? (
        <ErrorState error={perfError} onRetry={onRetry} />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              loading={loadingPerf}
              label="WAPE"
              value={formatPercent(perfData?.wape)}
              subtitle="Weighted absolute % error"
              icon={Activity}
              tone="teal"
            />
            <KpiCard
              loading={loadingPerf}
              label="MAE"
              value={fmtLitres(perfData?.mae, 1)}
              subtitle="Mean absolute error per obs"
              icon={TrendingUp}
            />
            <KpiCard
              loading={loadingPerf}
              label="Forecast Bias"
              value={formatPercent(perfData?.bias_pct)}
              subtitle="Positive = over-forecast"
            />
            <KpiCard
              loading={loadingPerf}
              label="Matched Observations"
              value={perfData?.observation_count ?? 0}
              subtitle={perfData?.note || 'Forecasts paired with actuals'}
            />
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Actual vs Predicted Series</CardTitle>
              <CardDescription>Daily comparison across matched observations</CardDescription>
            </CardHeader>
            <CardBody>
              {!perfData?.series?.length ? (
                <EmptyState
                  title="No matched observations"
                  description={perfData?.note || 'Generate forecasts and record actual collections to view error trends.'}
                />
              ) : (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      data={perfData.series.map((s) => ({
                        label: fmtDate(s.date),
                        actual_l: s.actual_l,
                        predicted_l: s.predicted_l,
                      }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                      <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                      <Tooltip
                        formatter={(val, name) => [fmtLitres(val), name]}
                        contentStyle={{ borderRadius: '8px', borderColor: '#E2E8F0', fontSize: '12px' }}
                      />
                      <Legend />
                      <Line type="monotone" dataKey="actual_l" name="Actual (L)" stroke="#14283D" strokeWidth={2.5} dot={{ r: 3 }} />
                      <Line type="monotone" dataKey="predicted_l" name="Predicted (L)" stroke="#159B91" strokeWidth={2} strokeDasharray="5 3" dot={{ r: 3 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </CardBody>
          </Card>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Accuracy by Centre</CardTitle>
              </CardHeader>
              <Table
                loading={loadingPerf}
                rows={perfData?.by_centre || []}
                rowKey={(r) => r.centre_id}
                emptyMessage="No centre-level observations in this window."
                columns={[
                  { key: 'centre_name', label: 'Centre' },
                  { key: 'observation_count', label: 'Obs', align: 'right' },
                  { key: 'mae', label: 'MAE', align: 'right', render: (r) => fmtLitres(r.mae, 1) },
                  { key: 'wape', label: 'WAPE', align: 'right', render: (r) => formatPercent(r.wape) },
                  { key: 'bias_pct', label: 'Bias', align: 'right', render: (r) => formatPercent(r.bias_pct) },
                ]}
              />
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Backtest Model Evaluations</CardTitle>
                <CardDescription>Saved model comparison runs</CardDescription>
              </CardHeader>
              <Table
                loading={loadingPerf}
                rows={evalData.items || []}
                emptyMessage="No model evaluations run yet. Click Backtest Models above."
                columns={[
                  { key: 'model_name', label: 'Model', render: (r) => formatMethod(r.model_name) },
                  {
                    key: 'window',
                    label: 'Window',
                    render: (r) => `${fmtDate(r.evaluation_start)} – ${fmtDate(r.evaluation_end)}`,
                  },
                  { key: 'wape', label: 'WAPE', align: 'right', render: (r) => formatPercent(r.wape) },
                  { key: 'mae', label: 'MAE', align: 'right', render: (r) => fmtLitres(r.mae, 1) },
                  { key: 'created_at', label: 'Run At', render: (r) => fmtDateTime(r.created_at) },
                ]}
              />
            </Card>
          </div>
        </>
      )}
    </div>
  )
}
