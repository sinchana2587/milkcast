import { useCallback, useEffect, useState } from 'react'
import { Download, FileSpreadsheet } from 'lucide-react'
import {
  Button,
  Card,
  CardBody,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  Input,
  PageHeader,
  PageLoader,
  Select,
  Table,
  useToast,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { useCentresList } from '../../hooks/useCentresList'
import { reportsService } from '../../services/reportsService'
import { extractApiError } from '../../utils/errors'
import { formatNumber } from '../../utils/formatters'

export function ReportsPage() {
  const { user } = useAuth()
  const basePath = user?.role === 'ADMIN' ? '/admin' : '/manager'
  const { fmtDate, fmtDateTime } = useSettings()
  const toast = useToast()

  const [reportTypes, setReportTypes] = useState([])
  const [selectedType, setSelectedType] = useState('')
  const centres = useCentresList()

  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [centreId, setCentreId] = useState('')
  const [shift, setShift] = useState('')

  const [report, setReport] = useState(null)
  const [loadingTypes, setLoadingTypes] = useState(true)
  const [loadingReport, setLoadingReport] = useState(false)
  const [error, setError] = useState(null)
  const [exporting, setExporting] = useState(false)

  useEffect(() => {
    async function init() {
      setLoadingTypes(true)
      try {
        const typesRes = await reportsService.listTypes()
        setReportTypes(typesRes || [])
        if (typesRes?.length > 0) {
          setSelectedType(typesRes[0].type)
        }
      } catch (err) {
        setError(extractApiError(err))
      } finally {
        setLoadingTypes(false)
      }
    }
    init()
  }, [])

  const loadReport = useCallback(async () => {
    if (!selectedType) return
    setLoadingReport(true)
    setError(null)
    try {
      const data = await reportsService.getReport(selectedType, {
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        centre_id: centreId || undefined,
        shift: shift || undefined,
      })
      setReport(data)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoadingReport(false)
    }
  }, [selectedType, startDate, endDate, centreId, shift])

  useEffect(() => {
    loadReport()
  }, [loadReport])

  const handleExport = async () => {
    if (!selectedType) return
    setExporting(true)
    try {
      await reportsService.exportCsv(selectedType, {
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        centre_id: centreId || undefined,
        shift: shift || undefined,
      })
      toast.success('Report CSV downloaded.')
    } catch (err) {
      toast.error(extractApiError(err).message)
    } finally {
      setExporting(false)
    }
  }

  if (loadingTypes) return <PageLoader label="Loading report definitions..." />

  const currentTypeObj = reportTypes.find((t) => t.type === selectedType)

  const tableColumns = (report?.columns || []).map((col) => ({
    key: col.key,
    label: col.unit ? `${col.label} (${col.unit})` : col.label,
    align: col.unit === 'L' || col.unit === '%' || col.unit === 'count' ? 'right' : 'left',
    render: (row) => {
      const val = row[col.key]
      if (val === null || val === undefined) return '—'
      if (typeof val === 'number') return <span className="tabular-nums">{formatNumber(val)}</span>
      if (col.key.includes('date') && /^\d{4}-\d{2}-\d{2}$/.test(String(val))) return fmtDate(val)
      return String(val)
    },
  }))

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & Analytics"
        subtitle="Generate procurement, forecast error, and capacity utilization reports with CSV export."
        breadcrumbs={[{ label: 'Dashboard', to: basePath }, { label: 'Reports & Analytics' }]}
        actions={
          <Button size="sm" onClick={handleExport} loading={exporting} disabled={!selectedType}>
            <Download className="h-4 w-4" />
            Export CSV
          </Button>
        }
      />

      {/* Report Type Selector Grid */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {reportTypes.map((rt) => {
          const active = rt.type === selectedType
          return (
            <button
              key={rt.type}
              type="button"
              onClick={() => setSelectedType(rt.type)}
              className={`rounded-xl border p-3.5 text-left transition-colors cursor-pointer ${
                active
                  ? 'border-[#159B91] bg-[#EFFAF9] ring-1 ring-[#159B91]'
                  : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <div className="flex items-center gap-2">
                <FileSpreadsheet className={`h-4 w-4 shrink-0 ${active ? 'text-[#159B91]' : 'text-slate-400'}`} />
                <span className="text-sm font-semibold text-slate-900 truncate">{rt.title}</span>
              </div>
              <p className="mt-1 text-xs text-slate-500 line-clamp-2">{rt.description}</p>
            </button>
          )
        })}
      </div>

      {/* Filters + Report Table */}
      <Card>
        <CardHeader>
          <CardTitle>{report?.title || currentTypeObj?.title || 'Report Output'}</CardTitle>
          <CardDescription>
            {report?.meta
              ? `Generated ${fmtDateTime(report.meta.generated_at)} · Range ${fmtDate(report.meta.start_date)} – ${fmtDate(report.meta.end_date)}`
              : currentTypeObj?.description}
          </CardDescription>
        </CardHeader>

        <CardBody className="border-b border-slate-100">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Input
              type="date"
              aria-label="Start date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
            <Input
              type="date"
              aria-label="End date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
            />
            <Select
              aria-label="Filter by centre"
              value={centreId}
              onChange={(e) => setCentreId(e.target.value)}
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
              onChange={(e) => setShift(e.target.value)}
            >
              <option value="">All shifts</option>
              <option value="MORNING">Morning</option>
              <option value="EVENING">Evening</option>
            </Select>
          </div>
        </CardBody>

        {error ? (
          <div className="p-5">
            <ErrorState error={error} onRetry={loadReport} />
          </div>
        ) : !report ? (
          <div className="p-6">
            <EmptyState title="Select a report type" description="Choose one of the report templates above." />
          </div>
        ) : (
          <>
            <Table
              loading={loadingReport}
              columns={tableColumns}
              rows={report.rows || []}
              rowKey={(_, idx) => idx}
              emptyMessage="No rows matched this report filter."
            />
            {report.totals && (
              <div className="border-t border-slate-200 bg-slate-50 px-5 py-3">
                <div className="flex flex-wrap items-center gap-6 text-xs">
                  <span className="font-bold uppercase tracking-wider text-slate-600">Totals:</span>
                  {Object.entries(report.totals).map(([k, v]) => (
                    <span key={k} className="text-slate-700">
                      <span className="text-slate-500">{k.replace(/_/g, ' ')}:</span>{' '}
                      <strong className="tabular-nums text-slate-900">
                        {typeof v === 'number' ? formatNumber(v) : String(v ?? '—')}
                      </strong>
                    </span>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </Card>
    </div>
  )
}
