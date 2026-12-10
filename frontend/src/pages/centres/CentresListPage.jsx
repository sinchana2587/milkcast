import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Edit2, Plus, Power, Search } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardBody,
  ConfirmDialog,
  ErrorState,
  Input,
  PageHeader,
  Pagination,
  Select,
  Table,
  useToast,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { useDebounce } from '../../hooks/useDebounce'
import { centresService } from '../../services/centresService'
import { extractApiError } from '../../utils/errors'
import { CentreFormModal } from './CentreFormModal'

export function CentresListPage() {
  const navigate = useNavigate()
  const toast = useToast()
  const { user } = useAuth()
  const { fmtLitres, fmtDate } = useSettings()
  const isAdmin = user?.role === 'ADMIN'
  const basePath = isAdmin ? '/admin' : '/manager'

  const [search, setSearch] = useState('')
  const debouncedSearch = useDebounce(search, 300)
  const [statusFilter, setStatusFilter] = useState('')
  const [districtFilter, setDistrictFilter] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [sortBy, setSortBy] = useState('name')
  const [sortDir, setSortDir] = useState('asc')

  const [data, setData] = useState({ items: [], total: 0, page: 1, pages: 1 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const [modalOpen, setModalOpen] = useState(false)
  const [editingCentre, setEditingCentre] = useState(null)
  const [statusTarget, setStatusTarget] = useState(null)
  const [toggling, setToggling] = useState(false)

  const fetchCentres = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await centresService.listCentres({
        q: debouncedSearch,
        is_active: statusFilter === '' ? undefined : statusFilter === 'true',
        district: districtFilter.trim() || undefined,
        page,
        page_size: pageSize,
        sort_by: sortBy,
        sort_dir: sortDir,
      })
      setData(res)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [debouncedSearch, statusFilter, districtFilter, page, pageSize, sortBy, sortDir])

  useEffect(() => {
    fetchCentres()
  }, [fetchCentres])

  const handleSort = (key) => {
    if (sortBy === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortBy(key)
      setSortDir('asc')
    }
    setPage(1)
  }

  const handleToggleStatus = async () => {
    if (!statusTarget) return
    setToggling(true)
    try {
      const next = !statusTarget.is_active
      await centresService.updateCentreStatus(statusTarget.id, next)
      toast.success(`Centre ${statusTarget.name} ${next ? 'activated' : 'deactivated'}.`)
      setStatusTarget(null)
      fetchCentres()
    } catch (err) {
      toast.error(extractApiError(err).message)
    } finally {
      setToggling(false)
    }
  }

  const columns = [
    {
      key: 'centre_code',
      label: 'Code',
      sortKey: 'centre_code',
      render: (row) => (
        <span className="font-mono text-xs font-semibold text-slate-800">{row.centre_code}</span>
      ),
    },
    {
      key: 'name',
      label: 'Centre Name',
      sortKey: 'name',
      render: (row) => (
        <div>
          <p className="font-semibold text-slate-900">{row.name}</p>
          {row.location && <p className="text-xs text-slate-500">{row.location}</p>}
        </div>
      ),
    },
    {
      key: 'district',
      label: 'District / State',
      sortKey: 'district',
      render: (row) =>
        [row.district, row.state].filter(Boolean).join(', ') || '—',
    },
    {
      key: 'installed_capacity_l',
      label: 'Installed Capacity',
      sortKey: 'installed_capacity_l',
      align: 'right',
      render: (row) => <span className="font-medium">{fmtLitres(row.installed_capacity_l)}</span>,
    },
    {
      key: 'operators',
      label: 'Operators',
      render: (row) =>
        row.operators?.length ? (
          <span className="text-xs text-slate-700">
            {row.operators.map((op) => op.name).join(', ')}
          </span>
        ) : (
          <span className="text-xs text-slate-400">Unassigned</span>
        ),
    },
    {
      key: 'is_active',
      label: 'Status',
      render: (row) => (
        <Badge tone={row.is_active ? 'green' : 'neutral'}>
          {row.is_active ? 'Active' : 'Inactive'}
        </Badge>
      ),
    },
    {
      key: 'created_at',
      label: 'Created',
      sortKey: 'created_at',
      render: (row) => <span className="text-xs text-slate-500">{fmtDate(row.created_at)}</span>,
    },
    ...(isAdmin
      ? [
          {
            key: 'actions',
            label: 'Actions',
            align: 'right',
            render: (row) => (
              <div
                className="inline-flex items-center gap-1"
                onClick={(e) => e.stopPropagation()}
              >
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setEditingCentre(row)
                    setModalOpen(true)
                  }}
                  aria-label={`Edit ${row.name}`}
                >
                  <Edit2 className="h-3.5 w-3.5" />
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setStatusTarget(row)}
                  aria-label={row.is_active ? `Deactivate ${row.name}` : `Activate ${row.name}`}
                >
                  <Power className={`h-3.5 w-3.5 ${row.is_active ? 'text-amber-600' : 'text-emerald-600'}`} />
                </Button>
              </div>
            ),
          },
        ]
      : []),
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        title="Collection Centres"
        subtitle="Manage milk chilling centres, installed tank capacities, and assigned operators."
        breadcrumbs={[{ label: 'Dashboard', to: basePath }, { label: 'Collection Centres' }]}
        actions={
          isAdmin && (
            <Button
              onClick={() => {
                setEditingCentre(null)
                setModalOpen(true)
              }}
            >
              <Plus className="h-4 w-4" />
              Add Centre
            </Button>
          )
        }
      />

      <Card>
        <CardBody className="border-b border-slate-100">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="relative">
              <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
              <Input
                aria-label="Search centres"
                placeholder="Search by code, name, or location..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value)
                  setPage(1)
                }}
                className="pl-9"
              />
            </div>

            <Input
              aria-label="Filter by district"
              placeholder="Filter by district..."
              value={districtFilter}
              onChange={(e) => {
                setDistrictFilter(e.target.value)
                setPage(1)
              }}
            />

            <Select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value)
                setPage(1)
              }}
            >
              <option value="">All statuses</option>
              <option value="true">Active only</option>
              <option value="false">Inactive only</option>
            </Select>
          </div>
        </CardBody>

        {error ? (
          <div className="p-5">
            <ErrorState error={error} onRetry={fetchCentres} />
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
              onRowClick={(row) => navigate(`${basePath}/centres/${row.id}`)}
              emptyMessage="No collection centres match your filters."
            />
            <Pagination
              page={data.page}
              pages={data.pages}
              total={data.total}
              pageSize={pageSize}
              onPageChange={setPage}
              onPageSizeChange={(size) => {
                setPageSize(size)
                setPage(1)
              }}
            />
          </>
        )}
      </Card>

      <CentreFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        initialCentre={editingCentre}
        onSaved={fetchCentres}
      />

      <ConfirmDialog
        open={Boolean(statusTarget)}
        onClose={() => setStatusTarget(null)}
        onConfirm={handleToggleStatus}
        loading={toggling}
        variant={statusTarget?.is_active ? 'danger' : 'primary'}
        title={statusTarget?.is_active ? 'Deactivate Collection Centre?' : 'Activate Collection Centre?'}
        confirmLabel={statusTarget?.is_active ? 'Deactivate' : 'Activate'}
        message={
          statusTarget?.is_active
            ? `Deactivating ${statusTarget?.name} will prevent new milk collection submissions for this centre.`
            : `Reactivating ${statusTarget?.name} will allow operators and admins to record collections again.`
        }
      />
    </div>
  )
}
