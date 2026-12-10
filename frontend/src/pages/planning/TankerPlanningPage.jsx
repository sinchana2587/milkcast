import { useCallback, useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Info, Plus, Truck } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  ErrorState,
  FormAlert,
  FormField,
  Input,
  KpiCard,
  Modal,
  PageHeader,
  PageLoader,
  Select,
  Table,
  useToast,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { planningService } from '../../services/planningService'
import { extractApiError } from '../../utils/errors'
import { addDaysIso, getTodayIso } from '../../utils/formatters'

function TankerModal({ open, onClose, onSaved }) {
  const toast = useToast()
  const [formError, setFormError] = useState(null)
  const { register, handleSubmit, reset, formState: { isSubmitting } } = useForm({
    defaultValues: { tanker_code: '', registration_no: '', capacity_l: '10000', home_location: '', cost_per_trip: '' },
  })

  useEffect(() => {
    if (open) setFormError(null)
  }, [open])

  const onSubmit = async (v) => {
    setFormError(null)
    try {
      await planningService.createTanker({
        tanker_code: v.tanker_code.trim().toUpperCase(),
        registration_no: v.registration_no.trim() || null,
        capacity_l: Number(v.capacity_l),
        home_location: v.home_location.trim() || null,
        cost_per_trip: v.cost_per_trip !== '' ? Number(v.cost_per_trip) : null,
      })
      toast.success('Milk tanker added to fleet.')
      reset()
      onSaved()
      onClose()
    } catch (err) {
      setFormError(extractApiError(err).message)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Register Milk Tanker"
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="tanker-form" loading={isSubmitting}>Save Tanker</Button>
        </>
      }
    >
      <form id="tanker-form" onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <FormAlert message={formError} />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Tanker Code" htmlFor="tk-code" required>
            <Input id="tk-code" placeholder="TNK-01" {...register('tanker_code', { required: true })} />
          </FormField>
          <FormField label="Registration No." htmlFor="tk-reg">
            <Input id="tk-reg" placeholder="KA-09-M-1234" {...register('registration_no')} />
          </FormField>
          <FormField label="Capacity (L)" htmlFor="tk-cap" required>
            <Input id="tk-cap" type="number" min="100" {...register('capacity_l', { required: true })} />
          </FormField>
          <FormField label="Estimated Cost / Trip" htmlFor="tk-cost">
            <Input id="tk-cost" type="number" min="0" {...register('cost_per_trip')} />
          </FormField>
        </div>
        <FormField label="Home Location / Depot" htmlFor="tk-loc">
          <Input id="tk-loc" {...register('home_location')} />
        </FormField>
      </form>
    </Modal>
  )
}

function AssignmentModal({ open, onClose, targetCentre, targetDate, fleet, plants, onSaved }) {
  const toast = useToast()
  const [formError, setFormError] = useState(null)
  const { register, handleSubmit, reset, formState: { isSubmitting } } = useForm({
    defaultValues: { tanker_id: '', processing_plant_id: '', planned_litres: '', estimated_cost: '', notes: '' },
  })

  useEffect(() => {
    if (open && targetCentre) {
      setFormError(null)
      reset({
        tanker_id: '',
        processing_plant_id: plants[0]?.id ? String(plants[0].id) : '',
        planned_litres: String(targetCentre.uncovered_excess_l || ''),
        estimated_cost: '',
        notes: '',
      })
    }
  }, [open, targetCentre, plants, reset])

  const onSubmit = async (v) => {
    setFormError(null)
    try {
      await planningService.createAssignment({
        tanker_id: v.tanker_id ? Number(v.tanker_id) : null,
        centre_id: targetCentre.centre_id,
        processing_plant_id: v.processing_plant_id ? Number(v.processing_plant_id) : null,
        assignment_date: targetDate,
        planned_litres: Number(v.planned_litres),
        is_hired_estimate: !v.tanker_id,
        estimated_cost: v.estimated_cost !== '' ? Number(v.estimated_cost) : null,
        notes: v.notes.trim() || null,
      })
      toast.success('Tanker evacuation plan added.')
      onSaved()
      onClose()
    } catch (err) {
      setFormError(extractApiError(err).message)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Plan Evacuation — ${targetCentre?.centre_name || ''}`}
      description="Create a planned dispatch or external hire capacity estimate."
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="assign-tanker-form" loading={isSubmitting}>Save Plan</Button>
        </>
      }
    >
      <form id="assign-tanker-form" onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <FormAlert message={formError} />
        <FormField label="Assign Tanker" htmlFor="as-tanker">
          <Select id="as-tanker" {...register('tanker_id')}>
            <option value="">Hired Tanker (Capacity Estimate)</option>
            {fleet.map((t) => (
              <option key={t.id} value={t.id}>
                {t.tanker_code} ({t.capacity_l} L · {t.status})
              </option>
            ))}
          </Select>
        </FormField>
        <FormField label="Destination Processing Plant" htmlFor="as-plant">
          <Select id="as-plant" {...register('processing_plant_id')}>
            <option value="">Unspecified / Pool</option>
            {plants.map((p) => (
              <option key={p.id} value={p.id}>{p.plant_code} — {p.name}</option>
            ))}
          </Select>
        </FormField>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Planned Volume (L)" htmlFor="as-vol" required>
            <Input id="as-vol" type="number" step="1" min="1" {...register('planned_litres', { required: true })} />
          </FormField>
          <FormField label="Est. Cost (optional)" htmlFor="as-cost">
            <Input id="as-cost" type="number" step="1" min="0" {...register('estimated_cost')} />
          </FormField>
        </div>
        <FormField label="Notes" htmlFor="as-notes">
          <Input id="as-notes" {...register('notes')} />
        </FormField>
      </form>
    </Modal>
  )
}

export function TankerPlanningPage() {
  const { user } = useAuth()
  const { settings, fmtDate, fmtLitres } = useSettings()
  const toast = useToast()
  const isAdmin = user?.role === 'ADMIN'
  const defaultDate = addDaysIso(settings?.today || getTodayIso(), 1)

  const [targetDate, setTargetDate] = useState(defaultDate)
  const [reqData, setReqData] = useState(null)
  const [fleet, setFleet] = useState([])
  const [plants, setPlants] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [tankerModal, setTankerModal] = useState(false)
  const [assignCentre, setAssignCentre] = useState(null)

  useEffect(() => {
    if (settings?.today) setTargetDate(addDaysIso(settings.today, 1))
  }, [settings?.today])

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [req, fl, pl] = await Promise.all([
        planningService.getTankerRequirements({ target_date: targetDate }),
        planningService.listTankers(),
        planningService.listPlants(),
      ])
      setReqData(req)
      setFleet(fl || [])
      setPlants(pl || [])
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [targetDate])

  useEffect(() => {
    loadData()
  }, [loadData])

  const handleStatusChange = async (id, status) => {
    try {
      await planningService.updateAssignmentStatus(id, status)
      toast.success(`Assignment marked ${status.toLowerCase()}.`)
      loadData()
    } catch (err) {
      toast.error(extractApiError(err).message)
    }
  }

  if (loading) return <PageLoader label="Calculating tanker evacuation requirements..." />
  if (error) return <ErrorState error={error} onRetry={loadData} />

  return (
    <div className="space-y-6">
      <PageHeader
        title="Tanker & Transportation Planning"
        subtitle="Estimate emergency evacuation tanker loads before chilling centres overflow."
        actions={
          <div className="flex items-center gap-2">
            <Input
              type="date"
              aria-label="Target dispatch date"
              value={targetDate}
              onChange={(e) => setTargetDate(e.target.value)}
              className="w-44"
            />
            {isAdmin && (
              <Button size="sm" onClick={() => setTankerModal(true)}>
                <Plus className="h-4 w-4" />
                Add Tanker
              </Button>
            )}
          </div>
        }
      />

      <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-700">
        <Info className="h-4 w-4 shrink-0 text-[#159B91]" />
        <span>{reqData?.disclaimer}</span>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Overflow Requiring Evacuation"
          value={fmtLitres(reqData?.total_excess_requiring_evacuation_l)}
          subtitle={`Covered: ${fmtLitres(reqData?.total_planned_evacuation_l)}`}
          icon={Truck}
          tone={(reqData?.total_uncovered_excess_l ?? 0) > 0 ? 'red' : 'green'}
        />
        <KpiCard
          label="Uncovered Overflow"
          value={fmtLitres(reqData?.total_uncovered_excess_l)}
          subtitle={`Target ${fmtDate(targetDate)}`}
        />
        <KpiCard
          label="Est. Additional Tanker Loads"
          value={reqData?.estimated_total_additional_loads ?? 0}
          subtitle={`Based on ${fmtLitres(reqData?.standard_tanker_capacity_l)} / load`}
          tone={(reqData?.estimated_total_additional_loads ?? 0) > 0 ? 'amber' : 'green'}
        />
        <KpiCard
          label="Available Fleet Tankers"
          value={`${reqData?.available_fleet_count ?? 0} (${fmtLitres(reqData?.available_fleet_capacity_l)})`}
          subtitle={`Hired loads needed: ${reqData?.estimated_external_tankers_needed ?? 0}`}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Centres Requiring Evacuation</CardTitle>
            <CardDescription>Predicted arrivals exceeding available chilling headroom</CardDescription>
          </CardHeader>
          <Table
            rows={reqData?.centre_requirements || []}
            rowKey={(r) => r.centre_id}
            emptyMessage="No centre chilling overflows projected for this date."
            columns={[
              { key: 'centre_name', label: 'Centre', render: (r) => <strong>{r.centre_name}</strong> },
              { key: 'excess_requiring_evacuation_l', label: 'Overflow', align: 'right', render: (r) => fmtLitres(r.excess_requiring_evacuation_l) },
              { key: 'uncovered_excess_l', label: 'Uncovered', align: 'right', render: (r) => <strong className="text-[#DC5353]">{fmtLitres(r.uncovered_excess_l)}</strong> },
              { key: 'estimated_additional_loads', label: 'Est. Loads', align: 'right' },
              {
                key: 'action',
                label: '',
                align: 'right',
                render: (r) => (
                  <Button size="sm" variant="outline" onClick={() => setAssignCentre(r)}>
                    Plan Dispatch
                  </Button>
                ),
              },
            ]}
          />
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Planned Tanker Assignments ({fmtDate(targetDate)})</CardTitle>
          </CardHeader>
          <Table
            rows={reqData?.assignments || []}
            emptyMessage="No evacuation assignments scheduled for this date."
            columns={[
              { key: 'tanker_code', label: 'Tanker', render: (r) => <span className="font-mono text-xs font-semibold">{r.tanker_code}</span> },
              { key: 'centre_name', label: 'From Centre' },
              { key: 'planned_litres', label: 'Volume', align: 'right', render: (r) => fmtLitres(r.planned_litres) },
              { key: 'status', label: 'Status', render: (r) => <Badge tone={r.status === 'COMPLETED' ? 'green' : 'teal'}>{r.status}</Badge> },
              {
                key: 'actions',
                label: '',
                align: 'right',
                render: (r) =>
                  r.status === 'PLANNED' ? (
                    <Button size="sm" variant="ghost" onClick={() => handleStatusChange(r.id, 'DISPATCHED')}>
                      Dispatch
                    </Button>
                  ) : r.status === 'DISPATCHED' ? (
                    <Button size="sm" variant="ghost" onClick={() => handleStatusChange(r.id, 'COMPLETED')}>
                      Complete
                    </Button>
                  ) : null,
              },
            ]}
          />
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Union Tanker Fleet</CardTitle>
        </CardHeader>
        <Table
          rows={fleet}
          emptyMessage="No fleet tankers registered."
          columns={[
            { key: 'tanker_code', label: 'Code', render: (r) => <span className="font-mono font-semibold">{r.tanker_code}</span> },
            { key: 'registration_no', label: 'Registration', render: (r) => r.registration_no || '—' },
            { key: 'capacity_l', label: 'Capacity', align: 'right', render: (r) => fmtLitres(r.capacity_l) },
            { key: 'home_location', label: 'Depot', render: (r) => r.home_location || '—' },
            { key: 'status', label: 'Status', render: (r) => <Badge tone={r.status === 'AVAILABLE' ? 'green' : 'amber'}>{r.status}</Badge> },
          ]}
        />
      </Card>

      {isAdmin && (
        <TankerModal open={tankerModal} onClose={() => setTankerModal(false)} onSaved={loadData} />
      )}
      <AssignmentModal
        open={Boolean(assignCentre)}
        onClose={() => setAssignCentre(null)}
        targetCentre={assignCentre}
        targetDate={targetDate}
        fleet={fleet}
        plants={plants}
        onSaved={loadData}
      />
    </div>
  )
}
