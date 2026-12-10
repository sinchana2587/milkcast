import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Download, PlusCircle, Search, Upload } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardBody,
  ErrorState,
  FormField,
  Input,
  KpiCard,
  Modal,
  PageHeader,
  Pagination,
  Select,
  Table,
  Textarea,
  useToast,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { useCentresList } from '../../hooks/useCentresList'
import { useDebounce } from '../../hooks/useDebounce'
import { collectionsService } from '../../services/collectionsService'
import { extractApiError } from '../../utils/errors'
import { formatShift } from '../../utils/formatters'
import { CollectionDetailDrawer } from './CollectionDetailDrawer'
import { CorrectCollectionModal } from './CorrectCollectionModal'

export function CollectionHistoryPage() {
  const { user } = useAuth()
  const { fmtDate, fmtDateTime, fmtLitres } = useSettings()
  const toast = useToast()
  const [searchParams] = useSearchParams()

  const isAdmin = user?.role === 'ADMIN'
  const isManagerOrAdmin = user?.role === 'ADMIN' || user?.role === 'PROCUREMENT_MANAGER'
  const canEnter = isAdmin || user?.role === 'OPERATOR'
  const basePath = isAdmin ? '/admin' : user?.role === 'PROCUREMENT_MANAGER' ? '/manager' : '/centre'
  const entryPath = isAdmin ? '/admin/collections/new' : '/centre/collect'
  const centres = useCentresList({ enabled: isManagerOrAdmin })

  const [centreId, setCentreId] = useState('')
  const [shift, setShift] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [search, setSearch] = useState('')
  const debouncedSearch = useDebounce(search, 300)

  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [sortBy, setSortBy] = useState('collection_date')
  const [sortDir, setSortDir] = useState('desc')

  const [data, setData] = useState({ items: [], total: 0, page: 1, pages: 1 })
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [exporting, setExporting] = useState(false)

  const [selectedId, setSelectedId] = useState(() => {
    const hl = searchParams.get('highlight')
    return hl ? Number(hl) : null
  })
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [correctModalOpen, setCorrectModalOpen] = useState(false)
  const [importOpen, setImportOpen] = useState(false)
  const [csvText, setCsvText] = useState(
    'centre_code,collection_date,shift,quantity_l,farmer_count,fat_pct,snf_pct\n'
  )
  const [importing, setImporting] = useState(false)

  const handleImportCsv = async () => {
    setImporting(true)
    try {
      const res = await collectionsService.importCsv({ csv_text: csvText, skip_duplicates: true })
      toast.success(
        `Imported ${res.created_count} records${res.skipped_count ? `, skipped ${res.skipped_count} duplicates` : ''}.`
      )
      setImportOpen(false)
      fetchCollections()
    } catch (err) {
      toast.error(extractApiError(err).message)
    } finally {
      setImporting(false)
    }
  }

  const fetchCollections = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const filterParams = {
        centre_id: centreId || undefined,
        shift: shift || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      }
      const [listRes, sumRes] = await Promise.all([
        collectionsService.listCollections({
          ...filterParams,
          q: debouncedSearch || undefined,
          page,
          page_size: pageSize,
          sort_by: sortBy,
          sort_dir: sortDir,
        }),
        collectionsService.getSummary(filterParams),
      ])
      setData(listRes)
      setSummary(sumRes)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [centreId, shift, startDate, endDate, debouncedSearch, page, pageSize, sortBy, sortDir])

  useEffect(() => {
    fetchCollections()
  }, [fetchCollections])

  const openDetail = useCallback(async (id) => {
    setSelectedId(id)
    setDetailLoading(true)
    try {
      const d = await collectionsService.getCollection(id)
      setDetail(d)
    } catch (err) {
      toast.error(extractApiError(err).message)
      setSelectedId(null)
    } finally {
      setDetailLoading(false)
    }
  }, [toast])

  useEffect(() => {
    const hl = searchParams.get('highlight')
    if (hl) {
      openDetail(Number(hl))
    }
  }, [searchParams, openDetail])

  const handleSort = (key) => {
    if (sortBy === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortBy(key)
      setSortDir('desc')
    }
    setPage(1)
  }

  const handleExport = async () => {
    setExporting(true)
    try {
      await collectionsService.exportCsv({
        centre_id: centreId || undefined,
        shift: shift || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      })
      toast.success('CSV export downloaded.')
    } catch (err) {
      toast.error(extractApiError(err).message)
    } finally {
      setExporting(false)
    }
  }

  const columns = [
    {
      key: 'collection_date',
      label: 'Date',
      sortKey: 'collection_date',
      render: (r) => <span className="font-medium text-slate-900">{fmtDate(r.collection_date)}</span>,
    },
    ...(isManagerOrAdmin
      ? [
          {
            key: 'centre_name',
            label: 'Centre',
            sortKey: 'centre_name',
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
      key: 'shift',
      label: 'Shift',
      sortKey: 'shift',
      render: (r) => (
        <Badge tone={r.shift === 'MORNING' ? 'teal' : 'navy'}>{formatShift(r.shift)}</Badge>
      ),
    },
    {
      key: 'quantity_l',
      label: 'Volume',
      sortKey: 'quantity_l',
      align: 'right',
      render: (r) => <strong className="text-slate-900">{fmtLitres(r.quantity_l)}</strong>,
    },
    {
      key: 'farmer_count',
      label: 'Farmers',
      align: 'right',
      render: (r) => r.farmer_count ?? '—',
    },
    {
      key: 'correction_count',
      label: 'Corrections',
      align: 'center',
      render: (r) =>
        r.correction_count > 0 ? (
          <Badge tone="amber">{r.correction_count} edited</Badge>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
    {
      key: 'recorded_by_name',
      label: 'Recorded By',
      render: (r) => r.recorded_by_name || '—',
    },
    {
      key: 'created_at',
      label: 'Logged At',
      sortKey: 'created_at',
      render: (r) => <span className="text-xs text-slate-500">{fmtDateTime(r.created_at)}</span>,
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        title="Collection History"
        subtitle="Audit-trailed milk arrival records across shifts and centres."
        breadcrumbs={[
          { label: isManagerOrAdmin ? 'Dashboard' : 'My Dashboard', to: basePath },
          { label: 'Collection History' },
        ]}
        actions={
          <>
            {isManagerOrAdmin && (
              <Button variant="outline" size="sm" onClick={() => setImportOpen(true)}>
                <Upload className="h-4 w-4" />
                Import CSV
              </Button>
            )}
            <Button variant="outline" size="sm" onClick={handleExport} loading={exporting}>
              <Download className="h-4 w-4" />
              Export CSV
            </Button>
            {canEnter && (
              <Link to={entryPath}>
                <Button size="sm">
                  <PlusCircle className="h-4 w-4" />
                  Record Collection
                </Button>
              </Link>
            )}
          </>
        }
      />

      {summary && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            label="Total Volume"
            value={fmtLitres(summary.total_l)}
            subtitle={`${summary.record_count} shift records · ${summary.days_with_data} days`}
            tone="teal"
          />
          <KpiCard
            label="Morning / Evening Split"
            value={fmtLitres(summary.morning_l)}
            subtitle={`Evening: ${fmtLitres(summary.evening_l)}`}
          />
          <KpiCard
            label="Average Daily Volume"
            value={fmtLitres(summary.average_daily_l)}
            subtitle="Across days with recorded data"
          />
          <KpiCard
            label="Peak Daily Arrival"
            value={fmtLitres(summary.max_daily_l)}
            subtitle={summary.max_daily_date ? `On ${fmtDate(summary.max_daily_date)}` : '—'}
          />
        </div>
      )}

      <Card>
        <CardBody className="border-b border-slate-100">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div className="relative">
              <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
              <Input
                aria-label="Search notes or centre"
                placeholder="Search notes..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value)
                  setPage(1)
                }}
                className="pl-9"
              />
            </div>

            {isManagerOrAdmin && (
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

            <Select
              aria-label="Filter by shift"
              value={shift}
              onChange={(e) => {
                setShift(e.target.value)
                setPage(1)
              }}
            >
              <option value="">All shifts</option>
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
          </div>
        </CardBody>

        {error ? (
          <div className="p-5">
            <ErrorState error={error} onRetry={fetchCollections} />
          </div>
        ) : (
          <>
            <Table
              columns={columns}
              rows={data.items}
              loading={loading}
              sortBy={sortBy}
              sortDir={sortDir}
              onSort={handleSort}
              onRowClick={(row) => openDetail(row.id)}
              emptyMessage="No collection entries found for the selected filters."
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

      <CollectionDetailDrawer
        open={Boolean(selectedId)}
        onClose={() => {
          setSelectedId(null)
          setDetail(null)
        }}
        detail={detail}
        loading={detailLoading}
        isAdmin={isAdmin}
        onOpenCorrect={() => setCorrectModalOpen(true)}
      />

      {isAdmin && (
        <CorrectCollectionModal
          open={correctModalOpen}
          onClose={() => setCorrectModalOpen(false)}
          record={detail}
          onCorrected={(updated) => {
            setDetail(updated)
            fetchCollections()
          }}
        />
      )}

      {isManagerOrAdmin && (
        <Modal
          open={importOpen}
          onClose={() => setImportOpen(false)}
          title="Import Milk Collections CSV"
          description="Bulk upload collection records using centre_code, collection_date (YYYY-MM-DD), shift (MORNING/EVENING), quantity_l, and optional farmer_count, fat_pct, snf_pct."
          size="lg"
          footer={
            <>
              <Button variant="outline" onClick={() => setImportOpen(false)} disabled={importing}>
                Cancel
              </Button>
              <Button onClick={handleImportCsv} loading={importing}>
                Import Records
              </Button>
            </>
          }
        >
          <FormField label="CSV Content" htmlFor="csv-import-box">
            <Textarea
              id="csv-import-box"
              rows={8}
              className="font-mono text-xs"
              value={csvText}
              onChange={(e) => setCsvText(e.target.value)}
            />
          </FormField>
        </Modal>
      )}
    </div>
  )
}
