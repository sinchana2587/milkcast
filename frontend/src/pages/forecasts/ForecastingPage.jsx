import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, FlaskConical, Play } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardBody,
  ErrorState,
  Input,
  PageHeader,
  Pagination,
  Select,
  Table,
} from '../../components/ui'
import { useSettings } from '../../context/SettingsContext'
import { useAuth } from '../../context/AuthContext'
import { useCentresList } from '../../hooks/useCentresList'
import { forecastsService } from '../../services/forecastsService'
import { extractApiError } from '../../utils/errors'
import { addDaysIso, formatMethod, formatShift, getTodayIso } from '../../utils/formatters'
import { EvaluateModelsModal } from './EvaluateModelsModal'
import { ForecastAccuracyTab } from './ForecastAccuracyTab'
import { ForecastDetailDrawer } from './ForecastDetailDrawer'
import { GenerateForecastModal } from './GenerateForecastModal'

export function ForecastingPage() {
  const { user } = useAuth()
  const basePath = user?.role === 'ADMIN' ? '/admin' : '/manager'
  const { settings, fmtDate, fmtLitres } = useSettings()
  const [activeTab, setActiveTab] = useState('schedule')

  const [hierarchyDays, setHierarchyDays] = useState(7)
  const [hierarchyData, setHierarchyData] = useState(null)
  const [loadingHierarchy, setLoadingHierarchy] = useState(false)
  const [hierarchyError, setHierarchyError] = useState(null)

  const centres = useCentresList()
  const [centreId, setCentreId] = useState('')
  const [shift, setShift] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [latestOnly, setLatestOnly] = useState(true)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)

  const [listData, setListData] = useState({ items: [], total: 0, page: 1, pages: 1 })
  const [loadingList, setLoadingList] = useState(true)
  const [listError, setListError] = useState(null)

  const [perfDays, setPerfDays] = useState(30)
  const [perfData, setPerfData] = useState(null)
  const [evalData, setEvalData] = useState({ items: [], total: 0, page: 1, pages: 1 })
  const [loadingPerf, setLoadingPerf] = useState(false)
  const [perfError, setPerfError] = useState(null)

  const [genOpen, setGenOpen] = useState(false)
  const [evalOpen, setEvalOpen] = useState(false)
  const [lastGenSummary, setLastGenSummary] = useState(null)
  const [selectedForecastId, setSelectedForecastId] = useState(null)

  const today = settings?.today || getTodayIso()
  const tomorrow = addDaysIso(today, 1)

  const fetchForecasts = useCallback(async () => {
    setLoadingList(true)
    setListError(null)
    try {
      const res = await forecastsService.list({
        centre_id: centreId || undefined,
        shift: shift || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        latest_only: latestOnly,
        page,
        page_size: pageSize,
      })
      setListData(res)
    } catch (err) {
      setListError(extractApiError(err))
    } finally {
      setLoadingList(false)
    }
  }, [centreId, shift, startDate, endDate, latestOnly, page, pageSize])

  const fetchPerformance = useCallback(async () => {
    setLoadingPerf(true)
    setPerfError(null)
    try {
      const [p, ev] = await Promise.all([
        forecastsService.getPerformance({ days: perfDays, centre_id: centreId || undefined }),
        forecastsService.listEvaluations({ page: 1, page_size: 20 }),
      ])
      setPerfData(p)
      setEvalData(ev)
    } catch (err) {
      setPerfError(extractApiError(err))
    } finally {
      setLoadingPerf(false)
    }
  }, [perfDays, centreId])

  const fetchHierarchy = useCallback(async () => {
    setLoadingHierarchy(true)
    setHierarchyError(null)
    try {
      const res = await forecastsService.getHierarchy({ days: hierarchyDays })
      setHierarchyData(res)
    } catch (err) {
      setHierarchyError(extractApiError(err))
    } finally {
      setLoadingHierarchy(false)
    }
  }, [hierarchyDays])

  useEffect(() => {
    fetchForecasts()
  }, [fetchForecasts])

  useEffect(() => {
    if (activeTab === 'accuracy') {
      fetchPerformance()
    } else if (activeTab === 'hierarchy') {
      fetchHierarchy()
    }
  }, [activeTab, fetchPerformance, fetchHierarchy])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Milk Arrival Forecasting"
        subtitle="Generate short-horizon predictions, inspect model drivers, and evaluate forecast accuracy."
        breadcrumbs={[{ label: 'Dashboard', to: basePath }, { label: 'Forecasting' }]}
        actions={
          <>
            <Button variant="outline" size="sm" onClick={() => setEvalOpen(true)}>
              <FlaskConical className="h-4 w-4" />
              Backtest Models
            </Button>
            <Button size="sm" onClick={() => setGenOpen(true)}>
              <Play className="h-4 w-4" />
              Generate Forecasts
            </Button>
          </>
        }
      />

      {lastGenSummary?.skipped?.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <div className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="h-4 w-4 text-[#D69A28]" />
            <span>
              Run #{lastGenSummary.run_id} skipped {lastGenSummary.skipped.length} target slots due to insufficient history
            </span>
          </div>
          <ul className="mt-2 list-disc pl-5 space-y-0.5">
            {lastGenSummary.skipped.slice(0, 5).map((s, idx) => (
              <li key={idx}>
                {s.centre_name} ({fmtDate(s.target_date)} · {formatShift(s.shift)}): {s.reason}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="border-b border-slate-200">
        <div className="flex gap-6">
          {[
            { id: 'schedule', label: 'Forecast Schedule' },
            { id: 'hierarchy', label: 'Union & Society Rollup' },
            { id: 'accuracy', label: 'Accuracy & Model Evaluation' },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`border-b-2 pb-3 text-sm font-semibold transition-colors cursor-pointer ${
                activeTab === tab.id
                  ? 'border-[#159B91] text-[#159B91]'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {activeTab === 'schedule' ? (
        <Card>
          <CardBody className="border-b border-slate-100">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <Select
                aria-label="Filter by centre"
                value={centreId}
                onChange={(e) => {
                  setCentreId(e.target.value)
                  setPage(1)
                }}
              >
                <option value="">All centres</option>
                {centres.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.centre_code} — {c.name}
                  </option>
                ))}
              </Select>

              <Select
                aria-label="Filter by shift"
                value={shift}
                onChange={(e) => {
                  setShift(e.target.value)
                  setPage(1)
                }}
              >
                <option value="">All shifts (incl. Daily)</option>
                <option value="DAILY">Daily Total</option>
                <option value="MORNING">Morning</option>
                <option value="EVENING">Evening</option>
              </Select>

              <Input
                type="date"
                aria-label="Start date"
                value={startDate}
                onChange={(e) => {
                  setStartDate(e.target.value)
                  setPage(1)
                }}
              />

              <Input
                type="date"
                aria-label="End date"
                value={endDate}
                onChange={(e) => {
                  setEndDate(e.target.value)
                  setPage(1)
                }}
              />

              <label className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={latestOnly}
                  onChange={(e) => {
                    setLatestOnly(e.target.checked)
                    setPage(1)
                  }}
                  className="h-4 w-4 rounded border-slate-300 text-[#159B91]"
                />
                <span>Latest run only</span>
              </label>
            </div>
          </CardBody>

          {listError ? (
            <div className="p-5">
              <ErrorState error={listError} onRetry={fetchForecasts} />
            </div>
          ) : (
            <>
              <Table
                loading={loadingList}
                rows={listData.items}
                onRowClick={(row) => setSelectedForecastId(row.id)}
                emptyMessage="No forecasts match the selected filters. Click Generate Forecasts to create a run."
                columns={[
                  {
                    key: 'target_date',
                    label: 'Target Date',
                    render: (r) => <span className="font-medium text-slate-900">{fmtDate(r.target_date)}</span>,
                  },
                  {
                    key: 'centre_name',
                    label: 'Centre',
                    render: (r) => (
                      <div>
                        <p className="font-medium text-slate-900">{r.centre_name}</p>
                        <p className="font-mono text-[11px] text-slate-500">{r.centre_code}</p>
                      </div>
                    ),
                  },
                  {
                    key: 'shift',
                    label: 'Shift',
                    render: (r) => <Badge tone={r.shift === 'DAILY' ? 'navy' : 'teal'}>{formatShift(r.shift)}</Badge>,
                  },
                  {
                    key: 'predicted_litres',
                    label: 'Predicted',
                    align: 'right',
                    render: (r) => <strong className="text-slate-900">{fmtLitres(r.predicted_litres)}</strong>,
                  },
                  {
                    key: 'interval',
                    label: 'Prediction Range',
                    align: 'right',
                    render: (r) =>
                      r.lower_bound != null && r.upper_bound != null ? (
                        <span className="text-xs text-slate-600 tabular-nums">
                          {fmtLitres(r.lower_bound)} – {fmtLitres(r.upper_bound)}
                        </span>
                      ) : (
                        '—'
                      ),
                  },
                  {
                    key: 'actual_litres',
                    label: 'Actual',
                    align: 'right',
                    render: (r) => (r.actual_litres != null ? fmtLitres(r.actual_litres) : '—'),
                  },
                  {
                    key: 'model_name',
                    label: 'Method',
                    render: (r) => (
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs text-slate-700">{r.method_label || formatMethod(r.model_name)}</span>
                        {r.is_fallback && <Badge tone="amber">Fallback</Badge>}
                      </div>
                    ),
                  },
                  {
                    key: 'data_sufficiency',
                    label: 'Confidence',
                    render: (r) => (
                      <Badge tone={r.data_sufficiency === 'SUFFICIENT' ? 'green' : 'amber'}>
                        {r.data_sufficiency}
                      </Badge>
                    ),
                  },
                ]}
              />
              <Pagination
                page={listData.page}
                pages={listData.pages}
                total={listData.total}
                pageSize={pageSize}
                onPageChange={setPage}
                onPageSizeChange={(s) => {
                  setPageSize(s)
                  setPage(1)
                }}
              />
            </>
          )}
        </Card>
      ) : activeTab === 'hierarchy' ? (
        <div className="space-y-6">
          <Card>
            <CardBody className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Union-Wide & Village Society Rollup</h3>
                <p className="text-xs text-slate-500">
                  Persisted daily & shift-level predictions aggregated across all active societies and centres.
                </p>
              </div>
              <Select
                aria-label="Rollup horizon"
                value={hierarchyDays}
                onChange={(e) => setHierarchyDays(Number(e.target.value))}
                className="w-40"
              >
                <option value={7}>Next 7 days</option>
                <option value={14}>Next 14 days</option>
                <option value={30}>Next 30 days</option>
              </Select>
            </CardBody>
            {hierarchyError ? (
              <div className="p-5">
                <ErrorState error={hierarchyError} onRetry={fetchHierarchy} />
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-6 border-t border-slate-100 p-5 lg:grid-cols-2">
                <div>
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Union Daily Expected Arrivals
                  </h4>
                  <Table
                    loading={loadingHierarchy}
                    rows={hierarchyData?.union_daily || []}
                    emptyMessage="No union daily forecasts found for this horizon. Generate forecasts first."
                    columns={[
                      { key: 'date', label: 'Date', render: (r) => fmtDate(r.date) },
                      { key: 'morning_l', label: 'Morning', align: 'right', render: (r) => fmtLitres(r.morning_l) },
                      { key: 'evening_l', label: 'Evening', align: 'right', render: (r) => fmtLitres(r.evening_l) },
                      {
                        key: 'predicted_l',
                        label: 'Total Expected',
                        align: 'right',
                        render: (r) => <span className="font-semibold text-slate-900">{fmtLitres(r.predicted_l)}</span>,
                      },
                    ]}
                  />
                </div>
                <div>
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Village Society Totals ({hierarchyDays}-Day Horizon)
                  </h4>
                  <Table
                    loading={loadingHierarchy}
                    rows={hierarchyData?.by_society || []}
                    emptyMessage="No society rollups found for this horizon."
                    columns={[
                      {
                        key: 'society_name',
                        label: 'Village Society',
                        render: (r) => (
                          <div>
                            <p className="font-medium text-slate-900">{r.society_name}</p>
                            <p className="font-mono text-[11px] text-slate-500">{r.society_code}</p>
                          </div>
                        ),
                      },
                      { key: 'centre_count', label: 'Centres', align: 'right' },
                      {
                        key: 'avg_daily_predicted_l',
                        label: 'Avg/Day',
                        align: 'right',
                        render: (r) => fmtLitres(r.avg_daily_predicted_l),
                      },
                      {
                        key: 'total_horizon_predicted_l',
                        label: 'Horizon Total',
                        align: 'right',
                        render: (r) => (
                          <span className="font-semibold text-slate-900">{fmtLitres(r.total_horizon_predicted_l)}</span>
                        ),
                      },
                    ]}
                  />
                </div>
              </div>
            )}
          </Card>
        </div>
      ) : (
        <ForecastAccuracyTab
          centres={centres}
          centreId={centreId}
          onCentreChange={setCentreId}
          perfDays={perfDays}
          onPerfDaysChange={setPerfDays}
          perfData={perfData}
          evalData={evalData}
          loadingPerf={loadingPerf}
          perfError={perfError}
          onRetry={fetchPerformance}
        />
      )}

      <GenerateForecastModal
        open={genOpen}
        onClose={() => setGenOpen(false)}
        centres={centres}
        defaultMethod={settings?.default_forecast_method}
        defaultStartDate={tomorrow}
        onGenerated={(res) => {
          setLastGenSummary(res)
          fetchForecasts()
        }}
      />

      <EvaluateModelsModal
        open={evalOpen}
        onClose={() => setEvalOpen(false)}
        centres={centres}
        defaultStart={addDaysIso(today, -30)}
        defaultEnd={today}
        onEvaluated={() => {
          setActiveTab('accuracy')
          fetchPerformance()
        }}
      />

      <ForecastDetailDrawer
        forecastId={selectedForecastId}
        onClose={() => setSelectedForecastId(null)}
      />
    </div>
  )
}
