import { useCallback, useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'
import { AlertCircle, CheckCircle2, ClipboardList, Droplets } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  FormField,
  Input,
  PageHeader,
  Select,
  Table,
  Textarea,
  useToast,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { useCentresList } from '../../hooks/useCentresList'
import { collectionsService } from '../../services/collectionsService'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'
import { formatShift, getTodayIso } from '../../utils/formatters'

export function CollectionEntryPage() {
  const { user } = useAuth()
  const { settings, fmtDate, fmtLitres } = useSettings()
  const toast = useToast()

  const isAdmin = user?.role === 'ADMIN'
  const defaultDate = settings?.today || getTodayIso()
  const centres = useCentresList({ activeOnly: true, enabled: isAdmin })

  const [recent, setRecent] = useState([])
  const [loadingRecent, setLoadingRecent] = useState(true)
  const [submitError, setSubmitError] = useState(null)
  const [duplicateExistingId, setDuplicateExistingId] = useState(null)
  const [lastSaved, setLastSaved] = useState(null)

  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({
    defaultValues: {
      centre_id: '',
      collection_date: defaultDate,
      shift: 'MORNING',
      quantity_l: '',
      farmer_count: '',
      notes: '',
    },
  })

  useEffect(() => {
    if (settings?.today) {
      reset((prev) => ({
        ...prev,
        collection_date: prev.collection_date || settings.today,
      }))
    }
  }, [settings?.today, reset])

  const loadContext = useCallback(async () => {
    setLoadingRecent(true)
    try {
      const colRes = await collectionsService.listCollections({
        page: 1,
        page_size: 8,
        sort_by: 'collection_date',
        sort_dir: 'desc',
      })
      setRecent(colRes?.items || [])
    } catch {
      // Non-fatal for entry screen
    } finally {
      setLoadingRecent(false)
    }
  }, [])

  useEffect(() => {
    loadContext()
  }, [loadContext])

  if (!isAdmin && !user?.centre?.id) {
    return (
      <div className="space-y-6">
        <PageHeader title="Record Collection" subtitle="Submit shift milk arrival volume" />
        <EmptyState
          title="No collection centre assigned"
          description="You must be assigned to an active collection centre before recording milk collections."
        />
      </div>
    )
  }

  const onSubmit = async (values) => {
    setSubmitError(null)
    setDuplicateExistingId(null)
    setLastSaved(null)

    const payload = {
      ...(isAdmin ? { centre_id: Number(values.centre_id) } : {}),
      collection_date: values.collection_date,
      shift: values.shift,
      quantity_l: Number(values.quantity_l),
      farmer_count: values.farmer_count !== '' ? Number(values.farmer_count) : null,
      contributing_farmer_count:
        values.contributing_farmer_count !== '' ? Number(values.contributing_farmer_count) : null,
      fat_pct: values.fat_pct !== '' ? Number(values.fat_pct) : null,
      snf_pct: values.snf_pct !== '' ? Number(values.snf_pct) : null,
      notes: values.notes.trim() || null,
    }

    try {
      const created = await collectionsService.createCollection(payload)
      setLastSaved(created)
      toast.success(
        `Recorded ${fmtLitres(created.quantity_l)} for ${created.centre_name} (${formatShift(created.shift)}).`
      )
      reset({
        centre_id: isAdmin ? values.centre_id : '',
        collection_date: values.collection_date,
        shift: values.shift === 'MORNING' ? 'EVENING' : 'MORNING',
        quantity_l: '',
        farmer_count: '',
        contributing_farmer_count: '',
        fat_pct: '',
        snf_pct: '',
        notes: '',
      })
      loadContext()
    } catch (err) {
      const parsed = extractApiError(err)
      applyServerFieldErrors(parsed.details, setError)
      if (parsed.code === 'DUPLICATE_COLLECTION' && parsed.details?.existing_id) {
        setDuplicateExistingId(parsed.details.existing_id)
      }
      setSubmitError(parsed.message)
    }
  }

  const historyPath = isAdmin ? '/admin/collections' : '/centre/history'

  return (
    <div className="space-y-6">
      <PageHeader
        title="Record Milk Collection"
        subtitle={
          isAdmin
            ? 'Submit a morning or evening shift collection for any active centre.'
            : `Recording shift arrivals for ${user.centre.name} (${user.centre.centre_code}).`
        }
        breadcrumbs={[
          { label: isAdmin ? 'Dashboard' : 'My Dashboard', to: isAdmin ? '/admin' : '/centre' },
          { label: 'Record Collection' },
        ]}
        actions={
          <Link to={historyPath}>
            <Button variant="outline" size="sm">
              <ClipboardList className="h-4 w-4" />
              View History
            </Button>
          </Link>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Shift Entry Form</CardTitle>
            <CardDescription>
              {!isAdmin && settings?.operator_backdate_days != null
                ? `Operators may back-date up to ${settings.operator_backdate_days} days.`
                : 'One record per centre, date, and shift.'}
            </CardDescription>
          </CardHeader>
          <CardBody>
            {lastSaved && (
              <div
                role="status"
                className="mb-4 flex items-start gap-2.5 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900"
              >
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#16A36A]" />
                <div>
                  <p className="font-semibold">Collection saved (#{lastSaved.id})</p>
                  <p className="mt-0.5">
                    {lastSaved.centre_name} · {fmtDate(lastSaved.collection_date)} · {formatShift(lastSaved.shift)} ·{' '}
                    <strong>{fmtLitres(lastSaved.quantity_l)}</strong>
                  </p>
                </div>
              </div>
            )}

            {submitError && (
              <div
                role="alert"
                className="mb-4 space-y-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-900"
              >
                <div className="flex items-start gap-2">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#DC5353]" />
                  <span className="font-medium">{submitError}</span>
                </div>
                {duplicateExistingId && (
                  <div className="pl-6">
                    <Link
                      to={`${historyPath}?highlight=${duplicateExistingId}`}
                      className="font-semibold text-[#159B91] underline"
                    >
                      View existing entry #{duplicateExistingId} in Collection History
                    </Link>
                  </div>
                )}
              </div>
            )}

            <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
              {isAdmin ? (
                <FormField
                  label="Collection Centre"
                  htmlFor="col-centre"
                  required
                  error={errors.centre_id?.message}
                >
                  <Select
                    id="col-centre"
                    error={errors.centre_id?.message}
                    {...register('centre_id', { required: 'Please select a collection centre' })}
                  >
                    <option value="">Select active centre...</option>
                    {centres.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.centre_code} — {c.name}
                      </option>
                    ))}
                  </Select>
                </FormField>
              ) : (
                <div className="rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs">
                  <span className="text-slate-500">Assigned Centre:</span>{' '}
                  <strong className="text-slate-900">
                    {user.centre.name} ({user.centre.centre_code})
                  </strong>
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <FormField
                  label="Collection Date"
                  htmlFor="col-date"
                  required
                  error={errors.collection_date?.message}
                >
                  <Input
                    id="col-date"
                    type="date"
                    max={settings?.today || getTodayIso()}
                    error={errors.collection_date?.message}
                    {...register('collection_date', { required: 'Collection date is required' })}
                  />
                </FormField>

                <FormField label="Shift" htmlFor="col-shift" required error={errors.shift?.message}>
                  <Select
                    id="col-shift"
                    error={errors.shift?.message}
                    {...register('shift', { required: 'Shift is required' })}
                  >
                    <option value="MORNING">Morning</option>
                    <option value="EVENING">Evening</option>
                  </Select>
                </FormField>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <FormField
                  label="Milk Quantity (Litres)"
                  htmlFor="col-quantity"
                  required
                  error={errors.quantity_l?.message}
                >
                  <Input
                    id="col-quantity"
                    type="number"
                    step="0.1"
                    min="0"
                    placeholder="e.g. 1450"
                    error={errors.quantity_l?.message}
                    {...register('quantity_l', {
                      required: 'Quantity in litres is required',
                      validate: (v) =>
                        (Number(v) >= 0 && Number(v) <= 1000000) || 'Must be between 0 and 1,000,000 L',
                    })}
                  />
                </FormField>

                <FormField
                  label="Farmer Count (optional)"
                  htmlFor="col-farmers"
                  error={errors.farmer_count?.message}
                >
                  <Input
                    id="col-farmers"
                    type="number"
                    min="0"
                    step="1"
                    placeholder="e.g. 84"
                    error={errors.farmer_count?.message}
                    {...register('farmer_count', {
                      validate: (v) =>
                        v === '' || (Number.isInteger(Number(v)) && Number(v) >= 0) || 'Must be a non-negative integer',
                    })}
                  />
                </FormField>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <FormField label="Contributing Farmers" htmlFor="col-contrib-farmers">
                  <Input
                    id="col-contrib-farmers"
                    type="number"
                    min="0"
                    step="1"
                    placeholder="e.g. 72"
                    {...register('contributing_farmer_count')}
                  />
                </FormField>
                <FormField label="Fat % (optional)" htmlFor="col-fat">
                  <Input
                    id="col-fat"
                    type="number"
                    min="0"
                    max="15"
                    step="0.01"
                    placeholder="e.g. 4.3"
                    {...register('fat_pct')}
                  />
                </FormField>
                <FormField label="SNF % (optional)" htmlFor="col-snf">
                  <Input
                    id="col-snf"
                    type="number"
                    min="0"
                    max="15"
                    step="0.01"
                    placeholder="e.g. 8.5"
                    {...register('snf_pct')}
                  />
                </FormField>
              </div>

              <FormField label="Notes (optional)" htmlFor="col-notes" error={errors.notes?.message}>
                <Textarea
                  id="col-notes"
                  rows={3}
                  placeholder="Optional quality, weather, or route observations..."
                  error={errors.notes?.message}
                  {...register('notes', {
                    maxLength: { value: 500, message: 'Maximum 500 characters' },
                  })}
                />
              </FormField>

              <Button type="submit" size="lg" loading={isSubmitting} className="w-full">
                <Droplets className="h-4 w-4" />
                Submit Collection
              </Button>
            </form>
          </CardBody>
        </Card>

        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle>Recently Recorded Entries</CardTitle>
            <CardDescription>Latest submissions for quick verification</CardDescription>
          </CardHeader>
          <Table
            loading={loadingRecent}
            rows={recent}
            emptyMessage="No recent collections found."
            columns={[
              {
                key: 'collection_date',
                label: 'Date',
                render: (r) => fmtDate(r.collection_date),
              },
              ...(isAdmin
                ? [
                    {
                      key: 'centre_name',
                      label: 'Centre',
                      render: (r) => (
                        <span className="font-medium text-slate-900">{r.centre_name}</span>
                      ),
                    },
                  ]
                : []),
              {
                key: 'shift',
                label: 'Shift',
                render: (r) => (
                  <Badge tone={r.shift === 'MORNING' ? 'teal' : 'navy'}>
                    {formatShift(r.shift)}
                  </Badge>
                ),
              },
              {
                key: 'quantity_l',
                label: 'Volume',
                align: 'right',
                render: (r) => <strong className="text-slate-900">{fmtLitres(r.quantity_l)}</strong>,
              },
              {
                key: 'farmer_count',
                label: 'Farmers',
                align: 'right',
                render: (r) => r.farmer_count ?? '—',
              },
            ]}
          />
        </Card>
      </div>
    </div>
  )
}
