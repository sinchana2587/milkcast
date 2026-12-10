import { useCallback, useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import {
  AlertStatusBadge,
  Button,
  Card,
  CardBody,
  ErrorState,
  Input,
  KpiCard,
  PageHeader,
  Pagination,
  Select,
  SeverityBadge,
  Table,
  useToast,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { useCentresList } from '../../hooks/useCentresList'
import { alertsService } from '../../services/alertsService'
import { extractApiError } from '../../utils/errors'
import { formatAlertType } from '../../utils/formatters'
import { AlertDetailDrawer } from './AlertDetailDrawer'

const ALERT_TYPES = [
  'CAPACITY_WARNING',
  'OVER_CAPACITY_RISK',
  'POTENTIAL_SURPLUS',
  'POTENTIAL_SHORTFALL',
  'MONSOON_TRANSITION',
  'FODDER_SHORTAGE',
  'HERD_HEALTH_CONCERN',
  'WEATHER_DATA_UNAVAILABLE',
  'UNUSUAL_INCREASE',
  'UNUSUAL_DECREASE',
  'UNUSUAL_TREND',
  'MISSING_COLLECTION',
  'HIGH_FORECAST_UNCERTAINTY',
  'CAPACITY_DATA_UNAVAILABLE',
]

export function AlertsPage() {
  const { user } = useAuth()
  const { fmtDate, fmtDateTime } = useSettings()
  const toast = useToast()
  const isAdmin = user?.role === 'ADMIN' || user?.role === 'PROCUREMENT_MANAGER'
  const basePath = user?.role === 'ADMIN' ? '/admin' : user?.role === 'PROCUREMENT_MANAGER' ? '/manager' : '/centre'
  const centres = useCentresList({ enabled: isAdmin })

  const [statusFilter, setStatusFilter] = useState('')
  const [severityFilter, setSeverityFilter] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [centreId, setCentreId] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')

  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [sortBy, setSortBy] = useState('created_at')
  const [sortDir, setSortDir] = useState('desc')

  const [data, setData] = useState({ items: [], total: 0, page: 1, pages: 1 })
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [evaluating, setEvaluating] = useState(false)

  const [selectedId, setSelectedId] = useState(null)
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [actionNote, setActionNote] = useState('')
  const [updatingStatus, setUpdatingStatus] = useState(false)

  const fetchAlerts = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [listRes, sumRes] = await Promise.all([
        alertsService.list({
          status: statusFilter || undefined,
          severity: severityFilter || undefined,
          type: typeFilter || undefined,
          centre_id: centreId || undefined,
          start_date: startDate || undefined,
          end_date: endDate || undefined,
          page,
          page_size: pageSize,
          sort_by: sortBy,
          sort_dir: sortDir,
        }),
        alertsService.getSummary(),
      ])
      setData(listRes)
      setSummary(sumRes)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [statusFilter, severityFilter, typeFilter, centreId, startDate, endDate, page, pageSize, sortBy, sortDir])

  useEffect(() => {
    fetchAlerts()
  }, [fetchAlerts])

  const openDetail = async (id) => {
    setSelectedId(id)
    setActionNote('')
    setDetailLoading(true)
    try {
      const res = await alertsService.getAlert(id)
      setDetail(res)
    } catch (err) {
      toast.error(extractApiError(err).message)
      setSelectedId(null)
    } finally {
      setDetailLoading(false)
    }
  }

  const handleSort = (key) => {
    if (sortBy === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortBy(key)
      setSortDir('desc')
    }
    setPage(1)
  }

  const handleEvaluate = async () => {
    setEvaluating(true)
    try {
      const res = await alertsService.evaluate({})
      toast.success(`Alert evaluation complete: ${res.created} created, ${res.updated} updated.`)
      fetchAlerts()
    } catch (err) {
      toast.error(extractApiError(err).message)
    } finally {
      setEvaluating(false)
    }
  }

  const handleUpdateStatus = async (nextStatus) => {
    if (!detail) return
    setUpdatingStatus(true)
    try {
      const updated = await alertsService.updateStatus(detail.id, {
        status: nextStatus,
        note: actionNote.trim() || null,
      })
      setDetail(updated)
      setActionNote('')
      toast.success(`Alert marked as ${nextStatus.toLowerCase()}.`)
      fetchAlerts()
    } catch (err) {
      toast.error(extractApiError(err).message)
    } finally {
      setUpdatingStatus(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={isAdmin ? 'Alerts & Recommendations' : 'My Centre Alerts'}
        subtitle="Operational capacity risks, unusual arrival shifts, and missing submission notifications."
        breadcrumbs={[
          { label: isAdmin ? 'Dashboard' : 'My Dashboard', to: basePath },
          { label: isAdmin ? 'Alerts & Recommendations' : 'My Alerts' },
        ]}
        actions={
          isAdmin && (
            <Button size="sm" onClick={handleEvaluate} loading={evaluating}>
              <RefreshCw className="h-4 w-4" />
              Evaluate Alerts
            </Button>
          )
        }
      />

      {summary && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <KpiCard label="Open Alerts" value={summary.open ?? 0} tone={(summary.open ?? 0) > 0 ? 'red' : 'green'} />
          <KpiCard label="Acknowledged" value={summary.acknowledged ?? 0} tone="amber" />
          <KpiCard label="Resolved (Last 7 Days)" value={summary.resolved_last_7_days ?? 0} tone="green" />
        </div>
      )}

      <Card>
        <CardBody className="border-b border-slate-100">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
            <Select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value)
                setPage(1)
              }}
            >
              <option value="">All statuses</option>
              <option value="OPEN">Open</option>
              <option value="ACKNOWLEDGED">Acknowledged</option>
              <option value="RESOLVED">Resolved</option>
            </Select>

            <Select
              aria-label="Filter by severity"
              value={severityFilter}
              onChange={(e) => {
                setSeverityFilter(e.target.value)
                setPage(1)
              }}
            >
              <option value="">All severities</option>
              <option value="CRITICAL">Critical</option>
              <option value="HIGH">High</option>
              <option value="WARNING">Warning</option>
              <option value="INFO">Info</option>
            </Select>

            <Select
              aria-label="Filter by type"
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value)
                setPage(1)
              }}
            >
              <option value="">All alert types</option>
              {ALERT_TYPES.map((t) => (
                <option key={t} value={t}>
                  {formatAlertType(t)}
                </option>
              ))}
            </Select>

            {isAdmin && (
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
            )}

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
          </div>
        </CardBody>

        {error ? (
          <div className="p-5">
            <ErrorState error={error} onRetry={fetchAlerts} />
          </div>
        ) : (
          <>
            <Table
              loading={loading}
              rows={data.items}
              sortBy={sortBy}
              sortDir={sortDir}
              onSort={handleSort}
              onRowClick={(r) => openDetail(r.id)}
              emptyMessage="No alerts match the selected filters."
              columns={[
                {
                  key: 'severity',
                  label: 'Severity',
                  sortKey: 'severity',
                  render: (r) => <SeverityBadge severity={r.severity} />,
                },
                {
                  key: 'title',
                  label: 'Alert',
                  render: (r) => (
                    <div className="max-w-md">
                      <p className="font-semibold text-slate-900">{r.title}</p>
                      <p className="text-xs text-slate-500 truncate">{r.recommendation || r.message}</p>
                    </div>
                  ),
                },
                ...(isAdmin
                  ? [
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
                    ]
                  : []),
                {
                  key: 'type',
                  label: 'Type',
                  render: (r) => <span className="text-xs text-slate-700">{formatAlertType(r.type)}</span>,
                },
                {
                  key: 'target_date',
                  label: 'Target Date',
                  render: (r) => (r.target_date ? fmtDate(r.target_date) : '—'),
                },
                {
                  key: 'status',
                  label: 'Status',
                  render: (r) => <AlertStatusBadge status={r.status} />,
                },
                {
                  key: 'created_at',
                  label: 'Created',
                  sortKey: 'created_at',
                  render: (r) => <span className="text-xs text-slate-500">{fmtDateTime(r.created_at)}</span>,
                },
              ]}
            />
            <Pagination
              page={data.page}
              pages={data.pages}
              total={data.total}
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

      <AlertDetailDrawer
        open={Boolean(selectedId)}
        onClose={() => {
          setSelectedId(null)
          setDetail(null)
        }}
        detail={detail}
        loading={detailLoading}
        isAdmin={isAdmin}
        actionNote={actionNote}
        onActionNoteChange={setActionNote}
        updatingStatus={updatingStatus}
        onUpdateStatus={handleUpdateStatus}
      />
    </div>
  )
}
