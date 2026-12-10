import { useCallback, useEffect, useState } from 'react'
import { Search } from 'lucide-react'
import {
  Badge,
  Card,
  CardBody,
  Drawer,
  ErrorState,
  Input,
  PageHeader,
  Pagination,
  Select,
  Table,
} from '../../components/ui'
import { useSettings } from '../../context/SettingsContext'
import { useDebounce } from '../../hooks/useDebounce'
import { auditService } from '../../services/auditService'
import { extractApiError } from '../../utils/errors'

export function AuditLogsPage() {
  const { fmtDateTime } = useSettings()

  const [actions, setActions] = useState([])
  const [actionFilter, setActionFilter] = useState('')
  const [entityFilter, setEntityFilter] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [search, setSearch] = useState('')
  const debouncedSearch = useDebounce(search, 300)

  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [data, setData] = useState({ items: [], total: 0, page: 1, pages: 1 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [selectedLog, setSelectedLog] = useState(null)

  useEffect(() => {
    auditService
      .listActions()
      .then((res) => setActions(Array.isArray(res) ? res : []))
      .catch(() => {})
  }, [])

  const fetchLogs = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await auditService.listLogs({
        action: actionFilter || undefined,
        entity_type: entityFilter || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        q: debouncedSearch || undefined,
        page,
        page_size: pageSize,
      })
      setData(res)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [actionFilter, entityFilter, startDate, endDate, debouncedSearch, page, pageSize])

  useEffect(() => {
    fetchLogs()
  }, [fetchLogs])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Audit Logs"
        subtitle="Immutable record of authentication events, corrections, forecast runs, and configuration changes."
        breadcrumbs={[{ label: 'Dashboard', to: '/admin' }, { label: 'Audit Logs' }]}
      />

      <Card>
        <CardBody className="border-b border-slate-100">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div className="relative">
              <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
              <Input
                aria-label="Search audit logs"
                placeholder="Search user, IP, or metadata..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value)
                  setPage(1)
                }}
                className="pl-9"
              />
            </div>

            <Select
              aria-label="Filter by action"
              value={actionFilter}
              onChange={(e) => {
                setActionFilter(e.target.value)
                setPage(1)
              }}
            >
              <option value="">All actions</option>
              {actions.map((act) => (
                <option key={act} value={act}>
                  {act}
                </option>
              ))}
            </Select>

            <Input
              aria-label="Filter by entity type"
              placeholder="Entity type (e.g. collection)"
              value={entityFilter}
              onChange={(e) => {
                setEntityFilter(e.target.value)
                setPage(1)
              }}
            />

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
            <ErrorState error={error} onRetry={fetchLogs} />
          </div>
        ) : (
          <>
            <Table
              loading={loading}
              rows={data.items}
              onRowClick={(r) => setSelectedLog(r)}
              emptyMessage="No audit log entries match the selected filters."
              columns={[
                {
                  key: 'created_at',
                  label: 'Timestamp',
                  render: (r) => <span className="text-xs text-slate-600">{fmtDateTime(r.created_at)}</span>,
                },
                {
                  key: 'user_name',
                  label: 'Actor',
                  render: (r) => (
                    <div>
                      <p className="text-xs font-semibold text-slate-900">{r.user_name || 'System'}</p>
                      {r.user_email && <p className="text-[11px] text-slate-500">{r.user_email}</p>}
                    </div>
                  ),
                },
                {
                  key: 'action',
                  label: 'Action',
                  render: (r) => <Badge tone="navy">{r.action}</Badge>,
                },
                {
                  key: 'entity',
                  label: 'Entity',
                  render: (r) =>
                    r.entity_type ? (
                      <span className="font-mono text-xs text-slate-700">
                        {r.entity_type}
                        {r.entity_id ? ` #${r.entity_id}` : ''}
                      </span>
                    ) : (
                      '—'
                    ),
                },
                {
                  key: 'ip_address',
                  label: 'IP Address',
                  render: (r) => <span className="font-mono text-xs text-slate-500">{r.ip_address || '—'}</span>,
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

      <Drawer
        open={Boolean(selectedLog)}
        onClose={() => setSelectedLog(null)}
        title={selectedLog ? `Audit Event #${selectedLog.id}` : 'Audit Event'}
        subtitle={selectedLog ? `${selectedLog.action} · ${fmtDateTime(selectedLog.created_at)}` : ''}
      >
        {selectedLog && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
              <div>
                <p className="text-slate-500">Actor</p>
                <p className="font-semibold text-slate-900">{selectedLog.user_name || 'System'}</p>
                {selectedLog.user_email && <p className="text-slate-500">{selectedLog.user_email}</p>}
              </div>
              <div>
                <p className="text-slate-500">IP Address</p>
                <p className="font-mono font-medium text-slate-900">{selectedLog.ip_address || '—'}</p>
              </div>
              <div>
                <p className="text-slate-500">Entity</p>
                <p className="font-mono text-slate-800">
                  {selectedLog.entity_type || '—'} {selectedLog.entity_id ? `#${selectedLog.entity_id}` : ''}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Action</p>
                <p className="font-semibold text-slate-900">{selectedLog.action}</p>
              </div>
            </div>

            <div>
              <p className="mb-1.5 font-semibold uppercase tracking-wider text-slate-500">Event Metadata</p>
              <pre className="overflow-x-auto rounded-lg border border-slate-200 bg-slate-950 p-4 font-mono text-[11px] text-slate-100">
                {JSON.stringify(selectedLog.metadata ?? {}, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  )
}
