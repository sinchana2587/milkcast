import { useCallback, useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Edit2, Plus, Search, Users } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardBody,
  ErrorState,
  FormAlert,
  FormField,
  Input,
  Modal,
  PageHeader,
  Pagination,
  Select,
  Table,
  useToast,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { useDebounce } from '../../hooks/useDebounce'
import { planningService } from '../../services/planningService'
import { societiesService } from '../../services/societiesService'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'

const EMPTY_SOC = {
  society_code: '',
  name: '',
  village: '',
  taluk: '',
  district: '',
  state: '',
  active_farmer_count: '',
  daily_collection_limit_l: '',
  route_name: '',
  processing_plant_id: '',
  is_active: true,
}

function SocietyFormModal({ open, onClose, initial, plants, onSaved }) {
  const toast = useToast()
  const isEdit = Boolean(initial)
  const [formError, setFormError] = useState(null)

  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ defaultValues: EMPTY_SOC })

  useEffect(() => {
    if (!open) return
    setFormError(null)
    reset(
      initial
        ? {
            society_code: initial.society_code || '',
            name: initial.name || '',
            village: initial.village || '',
            taluk: initial.taluk || '',
            district: initial.district || '',
            state: initial.state || '',
            active_farmer_count: initial.active_farmer_count ?? '',
            daily_collection_limit_l: initial.daily_collection_limit_l ?? '',
            route_name: initial.route_name || '',
            processing_plant_id: initial.processing_plant_id ? String(initial.processing_plant_id) : '',
            is_active: initial.is_active ?? true,
          }
        : EMPTY_SOC
    )
  }, [open, initial, reset])

  const onSubmit = async (values) => {
    setFormError(null)
    const payload = {
      society_code: values.society_code.trim().toUpperCase(),
      name: values.name.trim(),
      village: values.village.trim() || null,
      taluk: values.taluk.trim() || null,
      district: values.district.trim() || null,
      state: values.state.trim() || null,
      active_farmer_count: values.active_farmer_count !== '' ? Number(values.active_farmer_count) : null,
      daily_collection_limit_l: values.daily_collection_limit_l !== '' ? Number(values.daily_collection_limit_l) : null,
      route_name: values.route_name.trim() || null,
      processing_plant_id: values.processing_plant_id ? Number(values.processing_plant_id) : null,
      is_active: Boolean(values.is_active),
    }
    try {
      if (isEdit) {
        await societiesService.updateSociety(initial.id, payload)
        toast.success('Village society updated.')
      } else {
        await societiesService.createSociety(payload)
        toast.success('Village society created.')
      }
      onSaved()
      onClose()
    } catch (err) {
      const parsed = extractApiError(err)
      applyServerFieldErrors(parsed.details, setError)
      setFormError(parsed.message)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? `Edit Society — ${initial.society_code}` : 'New Village Dairy Society'}
      description="Group collection centres, farmer counts, and plant routing under cooperative societies."
      size="lg"
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" form="society-form" loading={isSubmitting}>
            {isEdit ? 'Save Changes' : 'Create Society'}
          </Button>
        </>
      }
    >
      <form id="society-form" onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <FormAlert message={formError} />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Society Code" htmlFor="soc-code" required error={errors.society_code?.message}>
            <Input
              id="soc-code"
              placeholder="VS-MANDYA-01"
              error={errors.society_code?.message}
              {...register('society_code', { required: 'Society code is required' })}
            />
          </FormField>
          <FormField label="Society Name" htmlFor="soc-name" required error={errors.name?.message}>
            <Input
              id="soc-name"
              placeholder="Siddapur Milk Producers Society"
              error={errors.name?.message}
              {...register('name', { required: 'Society name is required' })}
            />
          </FormField>
          <FormField label="Village" htmlFor="soc-village">
            <Input id="soc-village" {...register('village')} />
          </FormField>
          <FormField label="District" htmlFor="soc-district">
            <Input id="soc-district" {...register('district')} />
          </FormField>
          <FormField label="Active Farmers" htmlFor="soc-farmers">
            <Input id="soc-farmers" type="number" min="0" {...register('active_farmer_count')} />
          </FormField>
          <FormField label="Daily Limit (L, optional)" htmlFor="soc-limit">
            <Input id="soc-limit" type="number" min="1" step="0.1" {...register('daily_collection_limit_l')} />
          </FormField>
          <FormField label="Route Name" htmlFor="soc-route">
            <Input id="soc-route" placeholder="Route-A" {...register('route_name')} />
          </FormField>
          <FormField label="Processing Plant" htmlFor="soc-plant">
            <Select id="soc-plant" {...register('processing_plant_id')}>
              <option value="">None / Unassigned</option>
              {plants.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.plant_code} — {p.name}
                </option>
              ))}
            </Select>
          </FormField>
        </div>
      </form>
    </Modal>
  )
}

export function SocietiesPage() {
  const { user } = useAuth()
  const { fmtLitres } = useSettings()
  const isAdmin = user?.role === 'ADMIN'
  const basePath = isAdmin ? '/admin' : '/manager'

  const [search, setSearch] = useState('')
  const debounced = useDebounce(search, 300)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [data, setData] = useState({ items: [], total: 0, page: 1, pages: 1 })
  const [plants, setPlants] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState(null)

  const loadSocieties = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [socRes, plantRes] = await Promise.all([
        societiesService.list({ q: debounced || undefined, page, page_size: pageSize }),
        planningService.listPlants().catch(() => []),
      ])
      setData(socRes)
      setPlants(Array.isArray(plantRes) ? plantRes : [])
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [debounced, page, pageSize])

  useEffect(() => {
    loadSocieties()
  }, [loadSocieties])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Village Dairy Societies"
        subtitle="Union -> Village Society -> Collection Centre organizational hierarchy and farmer base."
        breadcrumbs={[{ label: 'Overview', to: basePath }, { label: 'Village Societies' }]}
        actions={
          isAdmin && (
            <Button
              onClick={() => {
                setEditing(null)
                setModalOpen(true)
              }}
            >
              <Plus className="h-4 w-4" />
              Add Village Society
            </Button>
          )
        }
      />

      <Card>
        <CardBody className="border-b border-slate-100">
          <div className="relative max-w-sm">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <Input
              aria-label="Search village societies"
              placeholder="Search code, society name, village..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
              className="pl-9"
            />
          </div>
        </CardBody>

        {error ? (
          <div className="p-5">
            <ErrorState error={error} onRetry={loadSocieties} />
          </div>
        ) : (
          <>
            <Table
              loading={loading}
              rows={data.items}
              emptyMessage="No village societies configured yet."
              columns={[
                {
                  key: 'society_code',
                  label: 'Code',
                  render: (r) => <span className="font-mono text-xs font-semibold">{r.society_code}</span>,
                },
                {
                  key: 'name',
                  label: 'Society',
                  render: (r) => (
                    <div>
                      <p className="font-semibold text-slate-900">{r.name}</p>
                      <p className="text-xs text-slate-500">{[r.village, r.district, r.state].filter(Boolean).join(', ') || '—'}</p>
                    </div>
                  ),
                },
                {
                  key: 'active_farmer_count',
                  label: 'Active Farmers',
                  align: 'right',
                  render: (r) => (
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-800">
                      <Users className="h-3.5 w-3.5 text-slate-400" />
                      {r.active_farmer_count ?? '—'}
                    </span>
                  ),
                },
                { key: 'centre_count', label: 'Centres', align: 'right' },
                {
                  key: 'daily_collection_limit_l',
                  label: 'Daily Limit',
                  align: 'right',
                  render: (r) => fmtLitres(r.daily_collection_limit_l),
                },
                {
                  key: 'processing_plant_name',
                  label: 'Destination Plant',
                  render: (r) => r.processing_plant_name || '—',
                },
                {
                  key: 'is_active',
                  label: 'Status',
                  render: (r) => <Badge tone={r.is_active ? 'green' : 'neutral'}>{r.is_active ? 'Active' : 'Inactive'}</Badge>,
                },
                ...(isAdmin
                  ? [
                      {
                        key: 'actions',
                        label: 'Actions',
                        align: 'right',
                        render: (r) => (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => {
                              setEditing(r)
                              setModalOpen(true)
                            }}
                          >
                            <Edit2 className="h-3.5 w-3.5" />
                          </Button>
                        ),
                      },
                    ]
                  : []),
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

      {isAdmin && (
        <SocietyFormModal
          open={modalOpen}
          onClose={() => setModalOpen(false)}
          initial={editing}
          plants={plants}
          onSaved={loadSocieties}
        />
      )}
    </div>
  )
}
