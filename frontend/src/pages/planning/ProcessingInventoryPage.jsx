import { useCallback, useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Factory, Package, Plus } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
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
import { getTodayIso } from '../../utils/formatters'

function PlantModal({ open, onClose, onSaved }) {
  const toast = useToast()
  const [formError, setFormError] = useState(null)
  const { register, handleSubmit, reset, formState: { isSubmitting } } = useForm({
    defaultValues: {
      plant_code: '',
      name: '',
      location: '',
      daily_processing_capacity_l: '',
      raw_milk_storage_capacity_l: '0',
      powder_conversion_ratio_pct: '',
      butter_conversion_ratio_pct: '',
    },
  })

  useEffect(() => {
    if (open) setFormError(null)
  }, [open])

  const onSubmit = async (v) => {
    setFormError(null)
    try {
      await planningService.createPlant({
        plant_code: v.plant_code.trim().toUpperCase(),
        name: v.name.trim(),
        location: v.location.trim() || null,
        daily_processing_capacity_l: Number(v.daily_processing_capacity_l),
        raw_milk_storage_capacity_l: Number(v.raw_milk_storage_capacity_l || 0),
        powder_conversion_ratio_pct: v.powder_conversion_ratio_pct !== '' ? Number(v.powder_conversion_ratio_pct) : null,
        butter_conversion_ratio_pct: v.butter_conversion_ratio_pct !== '' ? Number(v.butter_conversion_ratio_pct) : null,
      })
      toast.success('Processing plant created.')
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
      title="Register Dairy Processing Plant"
      description="Conversion ratios remain optional until explicitly configured for the plant."
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="plant-form" loading={isSubmitting}>Save Plant</Button>
        </>
      }
    >
      <form id="plant-form" onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <FormAlert message={formError} />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Plant Code" htmlFor="pl-code" required>
            <Input id="pl-code" placeholder="PLANT-MAIN" {...register('plant_code', { required: true })} />
          </FormField>
          <FormField label="Plant Name" htmlFor="pl-name" required>
            <Input id="pl-name" {...register('name', { required: true })} />
          </FormField>
          <FormField label="Daily Processing Cap. (L)" htmlFor="pl-proc" required>
            <Input id="pl-proc" type="number" min="1" {...register('daily_processing_capacity_l', { required: true })} />
          </FormField>
          <FormField label="Raw Storage Cap. (L)" htmlFor="pl-stor">
            <Input id="pl-stor" type="number" min="0" {...register('raw_milk_storage_capacity_l')} />
          </FormField>
          <FormField label="Powder Yield % (optional)" htmlFor="pl-pow">
            <Input id="pl-pow" type="number" step="0.1" min="0.1" max="50" {...register('powder_conversion_ratio_pct')} />
          </FormField>
          <FormField label="Butter Yield % (optional)" htmlFor="pl-but">
            <Input id="pl-but" type="number" step="0.1" min="0.1" max="50" {...register('butter_conversion_ratio_pct')} />
          </FormField>
        </div>
        <FormField label="Location" htmlFor="pl-loc">
          <Input id="pl-loc" {...register('location')} />
        </FormField>
      </form>
    </Modal>
  )
}

function InventoryModal({ open, onClose, plants, today, onSaved }) {
  const toast = useToast()
  const [formError, setFormError] = useState(null)
  const { register, handleSubmit, reset, formState: { isSubmitting } } = useForm({
    defaultValues: {
      processing_plant_id: '',
      record_date: today,
      raw_milk_received_l: '0',
      raw_milk_processed_l: '0',
      raw_milk_pending_l: '0',
      milk_powder_tonnes: '0',
      butter_tonnes: '0',
      notes: '',
    },
  })

  useEffect(() => {
    if (open) setFormError(null)
  }, [open])

  const onSubmit = async (v) => {
    setFormError(null)
    try {
      await planningService.recordInventory({
        processing_plant_id: v.processing_plant_id ? Number(v.processing_plant_id) : null,
        record_date: v.record_date,
        raw_milk_received_l: Number(v.raw_milk_received_l || 0),
        raw_milk_processed_l: Number(v.raw_milk_processed_l || 0),
        raw_milk_pending_l: Number(v.raw_milk_pending_l || 0),
        milk_powder_tonnes: Number(v.milk_powder_tonnes || 0),
        butter_tonnes: Number(v.butter_tonnes || 0),
        notes: v.notes.trim() || null,
      })
      toast.success('Processing & product inventory logged.')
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
      title="Log Processing & Product Inventory"
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="inv-form" loading={isSubmitting}>Save Inventory</Button>
        </>
      }
    >
      <form id="inv-form" onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <FormAlert message={formError} />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Date" htmlFor="iv-date" required>
            <Input id="iv-date" type="date" {...register('record_date', { required: true })} />
          </FormField>
          <FormField label="Plant" htmlFor="iv-plant">
            <Select id="iv-plant" {...register('processing_plant_id')}>
              <option value="">Union Pool</option>
              {plants.map((p) => (
                <option key={p.id} value={p.id}>{p.plant_code} — {p.name}</option>
              ))}
            </Select>
          </FormField>
          <FormField label="Raw Milk Received (L)" htmlFor="iv-rec">
            <Input id="iv-rec" type="number" min="0" {...register('raw_milk_received_l')} />
          </FormField>
          <FormField label="Raw Milk Processed (L)" htmlFor="iv-proc">
            <Input id="iv-proc" type="number" min="0" {...register('raw_milk_processed_l')} />
          </FormField>
          <FormField label="Pending Raw Milk (L)" htmlFor="iv-pend">
            <Input id="iv-pend" type="number" min="0" {...register('raw_milk_pending_l')} />
          </FormField>
          <FormField label="Milk Powder Stock (tonnes)" htmlFor="iv-pow">
            <Input id="iv-pow" type="number" step="0.1" min="0" {...register('milk_powder_tonnes')} />
          </FormField>
          <FormField label="Butter Stock (tonnes)" htmlFor="iv-but">
            <Input id="iv-but" type="number" step="0.1" min="0" {...register('butter_tonnes')} />
          </FormField>
        </div>
        <FormField label="Notes" htmlFor="iv-notes">
          <Input id="iv-notes" {...register('notes')} />
        </FormField>
      </form>
    </Modal>
  )
}

export function ProcessingInventoryPage() {
  const { user } = useAuth()
  const { settings, fmtDate, fmtLitres } = useSettings()
  const isAdmin = user?.role === 'ADMIN'
  const today = settings?.today || getTodayIso()

  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [plantOpen, setPlantOpen] = useState(false)
  const [invOpen, setInvOpen] = useState(false)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await planningService.getProcessingOverview()
      setData(res)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  if (loading) return <PageLoader label="Loading processing plants and inventory..." />
  if (error) return <ErrorState error={error} onRetry={loadData} />

  return (
    <div className="space-y-6">
      <PageHeader
        title="Processing & Product Inventory"
        subtitle="Track plant throughput limits, pending raw milk, milk powder and butter reserves."
        actions={
          <div className="flex flex-wrap gap-2">
            {isAdmin && (
              <Button variant="outline" size="sm" onClick={() => setPlantOpen(true)}>
                <Plus className="h-4 w-4" />
                Add Plant
              </Button>
            )}
            <Button size="sm" onClick={() => setInvOpen(true)}>
              <Plus className="h-4 w-4" />
              Log Inventory
            </Button>
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Daily Processing Capacity"
          value={fmtLitres(data?.total_daily_processing_capacity_l)}
          subtitle={`${data?.plant_count ?? 0} active plants`}
          icon={Factory}
          tone="teal"
        />
        <KpiCard
          label="Pending Raw Milk"
          value={fmtLitres(data?.total_pending_raw_milk_l)}
          subtitle={`Headroom: ${fmtLitres(data?.processing_headroom_l)}`}
        />
        <KpiCard
          label="Skim Milk Powder Stock"
          value={`${data?.total_milk_powder_tonnes ?? 0} t`}
          subtitle={
            data?.powder_inventory_high
              ? `Exceeds ${data?.excess_powder_threshold_tonnes} t alert threshold`
              : `Threshold: ${data?.excess_powder_threshold_tonnes} t`
          }
          icon={Package}
          tone={data?.powder_inventory_high ? 'red' : 'green'}
        />
        <KpiCard
          label="Butter Stock"
          value={`${data?.total_butter_tonnes ?? 0} t`}
          subtitle="Reported latest inventory"
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Dairy Processing Plants</CardTitle>
          <CardDescription>Configured conversion ratios and current storage status</CardDescription>
        </CardHeader>
        <Table
          rows={data?.plants || []}
          emptyMessage="No processing plants registered yet."
          columns={[
            { key: 'plant_code', label: 'Code', render: (r) => <span className="font-mono font-semibold">{r.plant_code}</span> },
            { key: 'name', label: 'Plant', render: (r) => <strong>{r.name}</strong> },
            { key: 'daily_processing_capacity_l', label: 'Daily Cap.', align: 'right', render: (r) => fmtLitres(r.daily_processing_capacity_l) },
            { key: 'raw_milk_pending_l', label: 'Pending Milk', align: 'right', render: (r) => fmtLitres(r.raw_milk_pending_l) },
            {
              key: 'powder_conversion_ratio_pct',
              label: 'Powder / Butter %',
              align: 'right',
              render: (r) =>
                r.powder_conversion_ratio_pct || r.butter_conversion_ratio_pct
                  ? `${r.powder_conversion_ratio_pct ?? '—'}% / ${r.butter_conversion_ratio_pct ?? '—'}%`
                  : 'Unconfigured',
            },
            { key: 'milk_powder_tonnes', label: 'Powder (t)', align: 'right', render: (r) => r.milk_powder_tonnes ?? '—' },
            { key: 'butter_tonnes', label: 'Butter (t)', align: 'right', render: (r) => r.butter_tonnes ?? '—' },
          ]}
        />
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Recent Inventory Log Entries</CardTitle>
        </CardHeader>
        <Table
          rows={data?.recent_inventory || []}
          emptyMessage="No inventory logs recorded yet."
          columns={[
            { key: 'record_date', label: 'Date', render: (r) => fmtDate(r.record_date) },
            { key: 'processing_plant_name', label: 'Plant' },
            { key: 'raw_milk_received_l', label: 'Received', align: 'right', render: (r) => fmtLitres(r.raw_milk_received_l) },
            { key: 'raw_milk_processed_l', label: 'Processed', align: 'right', render: (r) => fmtLitres(r.raw_milk_processed_l) },
            { key: 'milk_powder_tonnes', label: 'Powder (t)', align: 'right' },
            { key: 'butter_tonnes', label: 'Butter (t)', align: 'right' },
            { key: 'source', label: 'Source', render: (r) => <Badge tone="neutral">{r.source}</Badge> },
          ]}
        />
      </Card>

      {isAdmin && (
        <PlantModal open={plantOpen} onClose={() => setPlantOpen(false)} onSaved={loadData} />
      )}
      <InventoryModal
        open={invOpen}
        onClose={() => setInvOpen(false)}
        plants={data?.plants || []}
        today={today}
        onSaved={loadData}
      />
    </div>
  )
}
