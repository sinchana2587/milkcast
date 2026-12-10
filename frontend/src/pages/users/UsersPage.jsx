import { useCallback, useEffect, useState } from 'react'
import { Building2, Edit2, KeyRound, Plus, Power, Search } from 'lucide-react'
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
import { useCentresList } from '../../hooks/useCentresList'
import { useDebounce } from '../../hooks/useDebounce'
import { usersService } from '../../services/usersService'
import { extractApiError } from '../../utils/errors'
import { AssignCentreModal } from './AssignCentreModal'
import { ResetLinkModal } from './ResetLinkModal'
import { UserFormModal } from './UserFormModal'

export function UsersPage() {
  const { user: currentUser } = useAuth()
  const { fmtDateTime } = useSettings()
  const toast = useToast()
  const centres = useCentresList()

  const [search, setSearch] = useState('')
  const debouncedSearch = useDebounce(search, 300)
  const [roleFilter, setRoleFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [centreFilter, setCentreFilter] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [sortBy, setSortBy] = useState('name')
  const [sortDir, setSortDir] = useState('asc')

  const [data, setData] = useState({ items: [], total: 0, page: 1, pages: 1 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const [formOpen, setFormOpen] = useState(false)
  const [editingUser, setEditingUser] = useState(null)
  const [assignTarget, setAssignTarget] = useState(null)
  const [statusTarget, setStatusTarget] = useState(null)
  const [toggling, setToggling] = useState(false)
  const [resetResult, setResetResult] = useState(null)

  const fetchUsers = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await usersService.listUsers({
        q: debouncedSearch || undefined,
        role: roleFilter || undefined,
        is_active: statusFilter === '' ? undefined : statusFilter === 'true',
        centre_id: centreFilter || undefined,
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
  }, [debouncedSearch, roleFilter, statusFilter, centreFilter, page, pageSize, sortBy, sortDir])

  useEffect(() => {
    fetchUsers()
  }, [fetchUsers])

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
      await usersService.updateStatus(statusTarget.id, next)
      toast.success(`${statusTarget.name} ${next ? 'activated' : 'deactivated'}.`)
      setStatusTarget(null)
      fetchUsers()
    } catch (err) {
      toast.error(extractApiError(err).message)
    } finally {
      setToggling(false)
    }
  }

  const handleResetPassword = async (targetUser) => {
    try {
      const res = await usersService.resetPassword(targetUser.id)
      setResetResult({ user: targetUser, ...res })
      toast.success(res.message || 'Password reset link generated.')
    } catch (err) {
      toast.error(extractApiError(err).message)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="User Management"
        subtitle="Manage cooperative administrators, procurement managers, centre operators, and centre assignments."
        breadcrumbs={[{ label: 'Dashboard', to: '/admin' }, { label: 'User Management' }]}
        actions={
          <Button
            onClick={() => {
              setEditingUser(null)
              setFormOpen(true)
            }}
          >
            <Plus className="h-4 w-4" />
            Add User
          </Button>
        }
      />

      <Card>
        <CardBody className="border-b border-slate-100">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="relative">
              <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
              <Input
                aria-label="Search users"
                placeholder="Search name or email..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value)
                  setPage(1)
                }}
                className="pl-9"
              />
            </div>

            <Select
              aria-label="Filter by role"
              value={roleFilter}
              onChange={(e) => {
                setRoleFilter(e.target.value)
                setPage(1)
              }}
            >
              <option value="">All roles</option>
              <option value="ADMIN">Admin</option>
              <option value="PROCUREMENT_MANAGER">Procurement Manager</option>
              <option value="OPERATOR">Operator</option>
            </Select>

            <Select
              aria-label="Filter by centre"
              value={centreFilter}
              onChange={(e) => {
                setCentreFilter(e.target.value)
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
            <ErrorState error={error} onRetry={fetchUsers} />
          </div>
        ) : (
          <>
            <Table
              loading={loading}
              rows={data.items}
              sortBy={sortBy}
              sortDir={sortDir}
              onSort={handleSort}
              emptyMessage="No users match the selected filters."
              columns={[
                {
                  key: 'name',
                  label: 'User',
                  sortKey: 'name',
                  render: (r) => (
                    <div>
                      <p className="font-semibold text-slate-900">{r.name}</p>
                      <p className="text-xs text-slate-500">{r.email}</p>
                    </div>
                  ),
                },
                {
                  key: 'role',
                  label: 'Role',
                  render: (r) => (
                    <Badge tone={r.role === 'ADMIN' ? 'navy' : r.role === 'PROCUREMENT_MANAGER' ? 'amber' : 'teal'}>
                      {r.role}
                    </Badge>
                  ),
                },
                {
                  key: 'centre_name',
                  label: 'Assigned Centre',
                  render: (r) =>
                    r.centre_name ? (
                      <span className="text-xs font-medium text-slate-800">
                        {r.centre_name} ({r.centre_code})
                      </span>
                    ) : (
                      <span className="text-xs text-slate-400">Unassigned</span>
                    ),
                },
                {
                  key: 'is_active',
                  label: 'Status',
                  render: (r) => (
                    <div className="flex items-center gap-1.5">
                      <Badge tone={r.is_active ? 'green' : 'neutral'}>
                        {r.is_active ? 'Active' : 'Inactive'}
                      </Badge>
                      {r.must_change_password && <Badge tone="amber">Pwd Reset Req</Badge>}
                    </div>
                  ),
                },
                {
                  key: 'last_login_at',
                  label: 'Last Login',
                  sortKey: 'last_login_at',
                  render: (r) => <span className="text-xs text-slate-500">{fmtDateTime(r.last_login_at)}</span>,
                },
                {
                  key: 'actions',
                  label: 'Actions',
                  align: 'right',
                  render: (r) => {
                    const isSelf = r.id === currentUser?.id
                    return (
                      <div className="inline-flex items-center gap-1">
                        <Button
                          variant="ghost"
                          size="sm"
                          title="Edit user"
                          onClick={() => {
                            setEditingUser(r)
                            setFormOpen(true)
                          }}
                        >
                          <Edit2 className="h-3.5 w-3.5" />
                        </Button>
                        {r.role === 'OPERATOR' && (
                          <Button
                            variant="ghost"
                            size="sm"
                            title="Assign centre"
                            onClick={() => setAssignTarget(r)}
                          >
                            <Building2 className="h-3.5 w-3.5" />
                          </Button>
                        )}
                        <Button
                          variant="ghost"
                          size="sm"
                          title="Generate password reset link"
                          onClick={() => handleResetPassword(r)}
                        >
                          <KeyRound className="h-3.5 w-3.5" />
                        </Button>
                        {!isSelf && (
                          <Button
                            variant="ghost"
                            size="sm"
                            title={r.is_active ? 'Deactivate user' : 'Activate user'}
                            onClick={() => setStatusTarget(r)}
                          >
                            <Power className={`h-3.5 w-3.5 ${r.is_active ? 'text-amber-600' : 'text-emerald-600'}`} />
                          </Button>
                        )}
                      </div>
                    )
                  },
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

      <UserFormModal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        initialUser={editingUser}
        centres={centres}
        onSaved={fetchUsers}
      />

      <AssignCentreModal
        open={Boolean(assignTarget)}
        onClose={() => setAssignTarget(null)}
        userTarget={assignTarget}
        centres={centres}
        onSaved={fetchUsers}
      />

      <ConfirmDialog
        open={Boolean(statusTarget)}
        onClose={() => setStatusTarget(null)}
        onConfirm={handleToggleStatus}
        loading={toggling}
        variant={statusTarget?.is_active ? 'danger' : 'primary'}
        title={statusTarget?.is_active ? 'Deactivate User?' : 'Activate User?'}
        confirmLabel={statusTarget?.is_active ? 'Deactivate' : 'Activate'}
        message={
          statusTarget?.is_active
            ? `Deactivating ${statusTarget?.name} will immediately revoke all their active sessions.`
            : `Reactivating ${statusTarget?.name} will allow them to sign in again.`
        }
      />

      <ResetLinkModal resetResult={resetResult} onClose={() => setResetResult(null)} />
    </div>
  )
}
