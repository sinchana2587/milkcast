import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  Button,
  Card,
  CardBody,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
} from '../../components/ui'
import { useSettings } from '../../context/SettingsContext'
import { formatPercent } from '../../utils/formatters'

const TOOLTIP_STYLE = { borderRadius: '8px', borderColor: '#E2E8F0', fontSize: '12px' }

export function AdminDashboardCharts({ trends, outlook, perf, comparison, societyContributions, basePath = '/admin' }) {
  const { fmtDate, fmtLitres } = useSettings()

  const trendChartData = useMemo(() => {
    if (!trends?.series) return []
    const rollingMap = new Map((trends.rolling_7_day || []).map((r) => [r.date, r.value]))
    return trends.series.map((row) => ({
      date: row.date,
      label: fmtDate(row.date),
      morning_l: row.morning_l ?? 0,
      evening_l: row.evening_l ?? 0,
      total_l: row.total_l ?? 0,
      rolling_7d: rollingMap.get(row.date) ?? null,
    }))
  }, [trends, fmtDate])

  const outlookChartData = useMemo(() => {
    if (!outlook?.series) return []
    return outlook.series.map((row) => ({
      date: row.date,
      label: fmtDate(row.date),
      predicted_l: row.predicted_l,
      lower_l: row.lower_l,
      upper_l: row.upper_l,
      centres_covered: row.centres_covered,
    }))
  }, [outlook, fmtDate])

  const perfChartData = useMemo(() => {
    if (!perf?.series) return []
    return perf.series.map((row) => ({
      date: row.date,
      label: fmtDate(row.date),
      actual_l: row.actual_l,
      predicted_l: row.predicted_l,
    }))
  }, [perf, fmtDate])

  const comparisonData = useMemo(() => {
    if (!comparison?.items) return []
    return comparison.items.slice(0, 8).map((c) => ({
      name: c.centre_code || c.centre_name,
      fullName: c.centre_name,
      morning_l: c.morning_l ?? 0,
      evening_l: c.evening_l ?? 0,
      total_l: c.total_l ?? 0,
    }))
  }, [comparison])

  const societyData = useMemo(() => {
    if (!societyContributions?.items) return []
    return societyContributions.items.slice(0, 8).map((s) => ({
      name: s.society_code || s.society_name,
      fullName: s.society_name,
      total_l: s.total_l ?? 0,
    }))
  }, [societyContributions])

  return (
    <>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader
            action={
              <Link to={`${basePath}/collections`} className="text-xs font-medium text-[#159B91] hover:underline">
                View History
              </Link>
            }
          >
            <CardTitle>Collection Trends & 7-Day Rolling Average</CardTitle>
            <CardDescription>Daily morning and evening shift volumes</CardDescription>
          </CardHeader>
          <CardBody>
            {trendChartData.length === 0 ? (
              <EmptyState title="No collection trend data" description="Record shift collections to visualize daily volumes." />
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={trendChartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                    <Tooltip formatter={(val, name) => [fmtLitres(val), name]} contentStyle={TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <Bar dataKey="morning_l" name="Morning (L)" stackId="shifts" fill="#159B91" />
                    <Bar dataKey="evening_l" name="Evening (L)" stackId="shifts" fill="#14283D" radius={[3, 3, 0, 0]} />
                    <Line type="monotone" dataKey="rolling_7d" name="7-Day Rolling Avg" stroke="#D69A28" strokeWidth={2} dot={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            action={
              <Link to={`${basePath}/forecasts`} className="text-xs font-medium text-[#159B91] hover:underline">
                Forecasting
              </Link>
            }
          >
            <CardTitle>7-Day Arrival Forecast Outlook</CardTitle>
            <CardDescription>Expected total milk volume with prediction interval</CardDescription>
          </CardHeader>
          <CardBody>
            {outlookChartData.length === 0 ? (
              <EmptyState
                title="No upcoming forecasts"
                description="Generate a 7-day forecast run to inspect expected arrivals."
                action={
                  <Link to={`${basePath}/forecasts`}>
                    <Button size="sm">Generate Forecasts</Button>
                  </Link>
                }
              />
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={outlookChartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                    <Tooltip
                      formatter={(val, name) => [
                        Array.isArray(val) ? `${fmtLitres(val[0])} – ${fmtLitres(val[1])}` : fmtLitres(val),
                        name,
                      ]}
                      contentStyle={TOOLTIP_STYLE}
                    />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <Area type="monotone" dataKey="upper_l" name="Upper Bound" stroke="none" fill="#159B91" fillOpacity={0.14} />
                    <Line
                      type="monotone"
                      dataKey="predicted_l"
                      name="Predicted Arrival"
                      stroke="#159B91"
                      strokeWidth={2.5}
                      dot={{ r: 3.5, fill: '#159B91' }}
                    />
                    <Line
                      type="monotone"
                      dataKey="lower_l"
                      name="Lower Bound"
                      stroke="#94A3B8"
                      strokeDasharray="4 4"
                      strokeWidth={1.5}
                      dot={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardBody>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Centre Volume Comparison</CardTitle>
            <CardDescription>
              {comparison?.start_date && comparison?.end_date
                ? `${fmtDate(comparison.start_date)} – ${fmtDate(comparison.end_date)}`
                : 'Recent procurement volume by centre'}
            </CardDescription>
          </CardHeader>
          <CardBody>
            {comparisonData.length === 0 ? (
              <EmptyState title="No centre comparison data" description="No collections recorded in this window." />
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={comparisonData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748B' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                    <Tooltip formatter={(val, name) => [fmtLitres(val), name]} contentStyle={TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <Bar dataKey="morning_l" name="Morning (L)" stackId="a" fill="#159B91" />
                    <Bar dataKey="evening_l" name="Evening (L)" stackId="a" fill="#14283D" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Forecast vs Actual (Last 14 Days)</CardTitle>
            <CardDescription>
              {perf?.metrics?.observation_count
                ? `WAPE ${formatPercent(perf.metrics.wape)} · Bias ${formatPercent(perf.metrics.bias_pct)}`
                : 'Evaluating historical forecast accuracy'}
            </CardDescription>
          </CardHeader>
          <CardBody>
            {perfChartData.length === 0 ? (
              <EmptyState title="No forecast backtest pairs yet" description="Accuracy metrics appear once forecasted dates have actual collections." />
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={perfChartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                    <Tooltip formatter={(val, name) => [fmtLitres(val), name]} contentStyle={TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <Line type="monotone" dataKey="actual_l" name="Actual (L)" stroke="#14283D" strokeWidth={2.5} dot={{ r: 3 }} />
                    <Line type="monotone" dataKey="predicted_l" name="Forecast (L)" stroke="#159B91" strokeWidth={2} strokeDasharray="5 3" dot={{ r: 3 }} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardBody>
        </Card>
      </div>

      {societyData.length > 0 && (
        <Card>
          <CardHeader
            action={
              <Link to={`${basePath}/societies`} className="text-xs font-medium text-[#159B91] hover:underline">
                Manage Societies
              </Link>
            }
          >
            <CardTitle>Village Society Procurement Contribution</CardTitle>
            <CardDescription>Total milk volume grouped across union village milk societies</CardDescription>
          </CardHeader>
          <CardBody>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={societyData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748B' }} />
                  <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                  <Tooltip formatter={(val) => [fmtLitres(val), 'Society Volume']} contentStyle={TOOLTIP_STYLE} />
                  <Bar dataKey="total_l" name="Total Milk (L)" fill="#159B91" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardBody>
        </Card>
      )}
    </>
  )
}
