import { useCallback, useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { AlertTriangle, CheckCircle2, Plus } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardBody,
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
  RiskBadge,
  Select,
  Table,
  useToast,
} from '../../components/ui'
import { useSettings } from '../../context/SettingsContext'
import { planningService } from '../../services/planningService'
import { extractApiError } from '../../utils/errors'
import { addDaysIso, getTodayIso } from '../../utils/formatters'

function CommitmentModal({ open, onClose, defaultDate, onSaved }) {
  const toast = useToast()
  const [formError, setFormError] = useState(null)
  const { register, handleSubmit, reset, formState: { isSubmitting } } = useForm({
    defaultValues: { target_date: defaultDate, commitment_type: 'LIQUID_SALES', committed_litres: '', notes: '' },
  })

  useEffect(() => {
    if (open) {
      setFormError(null)
      reset({ target_date: defaultDate, commitment_type: 'LIQUID_SALES', committed_litres: '', notes: '' })
    }
  }, [open, defaultDate, reset])

  const onSubmit = async (v) => {
    setFormError(null)
    try {
      await planningService.createCommitment({
        target_date: v.target_date,
        commitment_type: v.commitment_type,
        committed_litres: Number(v.committed_litres),
        notes: v.notes.trim() || null,
      })
      toast.success('Supply commitment recorded.')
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
      title="Add Supply / Demand Commitment"
      description="Compare forecasted arrivals against contract and plant demand to detect shortfalls early."
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="commitment-form" loading={isSubmitting}>Save Commitment</Button>
        </>
      }
    >
      <form id="commitment-form" onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <FormAlert message={formError} />
        <FormField label="Target Date" htmlFor="cm-date" required>
          <Input id="cm-date" type="date" {...register('target_date', { required: true })} />
        </FormField>
        <FormField label="Commitment Type" htmlFor="cm-type">
          <Select id="cm-type" {...register('commitment_type')}>
            <option value="LIQUID_SALES">Liquid Milk Sales</option>
            <option value="CONTRACT_SUPPLY">Institutional Contract</option>
            <option value="PLANT_DEMAND">Processing Plant Demand</option>
          </Select>
        </FormField>
        <FormField label="Committed Volume (L)" htmlFor="cm-litres" required>
          <Input id="cm-litres" type="number" step="1" min="0" {...register('committed_litres', { required: true })} />
        </FormField>
        <FormField label="Notes" htmlFor="cm-notes">
          <Input id="cm-notes" {...register('notes')} />
        </FormField>
      </form>
    </Modal>
  )
}

export function SurplusShortfallPage() {
  const { settings, fmtDate, fmtLitres } = useSettings()
  const defaultTarget = addDaysIso(settings?.today || getTodayIso(), 1)
  const [targetDate, setTargetDate] = useState(defaultTarget)
  const [data, setData] = useState(null)
  const [commitments, setCommitments] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [modalOpen, setModalOpen] = useState(false)

  useEffect(() => {
    if (settings?.today) setTargetDate(addDaysIso(settings.today, 1))
  }, [settings?.today])

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [plan, cm] = await Promise.all([
        planningService.getSurplusShortfall({ target_date: targetDate }),
        planningService.listCommitments(),
      ])
      setData(plan)
      setCommitments(cm || [])
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [targetDate])

  useEffect(() => {
    loadData()
  }, [loadData])

  if (loading) return <PageLoader label="Evaluating union surplus and shortfall exposure..." />
  if (error) return <ErrorState error={error} onRetry={loadData} />

  return (
    <div className="space-y-6">
      <PageHeader
        title="Surplus & Shortfall Intelligence"
        subtitle="Compare predicted arrivals against chilling headroom, processing capacity, product stock and supply commitments."
        actions={
          <div className="flex items-center gap-2">
            <Input
              type="date"
              aria-label="Target date"
              value={targetDate}
              onChange={(e) => setTargetDate(e.target.value)}
              className="w-44"
            />
            <Button size="sm" onClick={() => setModalOpen(true)}>
              <Plus className="h-4 w-4" />
              Add Commitment
            </Button>
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <KpiCard
          label="Predicted Arrival"
          value={fmtLitres(data?.predicted_procurement_l)}
          subtitle={`${data?.centres_forecasted ?? 0} of ${data?.centres_total ?? 0} centres`}
          tone="teal"
        />
        <KpiCard
          label="Potential Surplus"
          value={fmtLitres(data?.potential_surplus_l)}
          subtitle={`Chilling overflow: ${fmtLitres(data?.chilling_overflow_l)}`}
          tone={(data?.potential_surplus_l ?? 0) > 0 ? 'amber' : 'green'}
        />
        <KpiCard
          label="Potential Shortfall"
          value={fmtLitres(data?.potential_shortfall_l)}
          subtitle={`Commitment: ${fmtLitres(data?.committed_requirement_l)}`}
          tone={(data?.potential_shortfall_l ?? 0) > 0 ? 'red' : 'green'}
        />
        <KpiCard
          label="Est. Tanker Loads"
          value={data?.tanker_summary?.estimated_additional_loads ?? 0}
          subtitle={`${fmtLitres(data?.tanker_summary?.uncovered_excess_l)} uncovered`}
        />
        <KpiCard
          label="Milk Powder Inventory"
          value={`${data?.milk_powder_inventory_tonnes ?? 0} t`}
          subtitle={data?.powder_inventory_high ? 'ELEVATED STOCK CAUTION' : 'Within stock threshold'}
          tone={data?.powder_inventory_high ? 'red' : 'default'}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Grounded Operational Recommendations</CardTitle>
            <CardDescription>Generated strictly from active capacity, commitments and inventory balances</CardDescription>
          </CardHeader>
          <CardBody className="space-y-3">
            {!data?.recommendations?.length ? (
              <div className="flex items-center gap-2 text-xs text-emerald-700">
                <CheckCircle2 className="h-4 w-4" />
                <span>Predicted intake aligns cleanly with chilling, processing and supply commitments.</span>
              </div>
            ) : (
              data.recommendations.map((rec, i) => (
                <div key={i} className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-slate-900 flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5 text-[#D69A28]" />
                      {rec.title}
                    </span>
                    <Badge tone={rec.priority === 'HIGH' ? 'red' : 'amber'}>{rec.priority}</Badge>
                  </div>
                  <p className="text-slate-600 leading-relaxed">{rec.detail}</p>
                </div>
              ))
            )}

            {data?.conversion_estimate && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-950 space-y-1">
                <p className="font-bold">
                  Configured Conversion Reference ({data.conversion_estimate.plant_name})
                </p>
                <p>
                  Surplus {fmtLitres(data.conversion_estimate.surplus_considered_l)} -&gt; ~
                  {data.conversion_estimate.estimated_powder_tonnes ?? '—'} t powder (@ {data.conversion_estimate.powder_ratio_pct ?? '—'}%) / ~
                  {data.conversion_estimate.estimated_butter_tonnes ?? '—'} t butter (@ {data.conversion_estimate.butter_ratio_pct ?? '—'}%).
                </p>
                {data.conversion_estimate.caution && (
                  <p className="font-semibold text-[#DC5353]">{data.conversion_estimate.caution}</p>
                )}
              </div>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Configured Supply Commitments</CardTitle>
            <CardDescription>Contract and liquid demand targets for {fmtDate(targetDate)}</CardDescription>
          </CardHeader>
          <Table
            rows={commitments}
            emptyMessage="No explicit supply commitments logged yet."
            columns={[
              { key: 'target_date', label: 'Target Date', render: (r) => fmtDate(r.target_date) },
              { key: 'commitment_type', label: 'Type', render: (r) => <Badge tone="navy">{r.commitment_type}</Badge> },
              { key: 'committed_litres', label: 'Committed', align: 'right', render: (r) => <strong>{fmtLitres(r.committed_litres)}</strong> },
              { key: 'notes', label: 'Notes', render: (r) => r.notes || '—' },
            ]}
          />
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Centre-Wise Headroom & Overflow Breakdown</CardTitle>
        </CardHeader>
        <Table
          rows={data?.centre_breakdown || []}
          rowKey={(r) => r.centre_id}
          columns={[
            { key: 'centre_name', label: 'Centre', render: (r) => <strong>{r.centre_name}</strong> },
            { key: 'predicted_milk_l', label: 'Predicted', align: 'right', render: (r) => fmtLitres(r.predicted_milk_l) },
            { key: 'available_capacity_l', label: 'Available Chilling', align: 'right', render: (r) => fmtLitres(r.available_capacity_l) },
            { key: 'excess_l', label: 'Overflow', align: 'right', render: (r) => <strong className="text-[#DC5353]">{fmtLitres(r.excess_l)}</strong> },
            { key: 'risk_level', label: 'Risk', render: (r) => <RiskBadge level={r.risk_level} /> },
          ]}
        />
      </Card>

      <CommitmentModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        defaultDate={targetDate}
        onSaved={loadData}
      />
    </div>
  )
}
