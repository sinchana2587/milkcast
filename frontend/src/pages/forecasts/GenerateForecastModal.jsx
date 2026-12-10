import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Play } from 'lucide-react'
import { Button, FormAlert, FormField, Input, Modal, Select, useToast } from '../../components/ui'
import { forecastsService } from '../../services/forecastsService'
import { extractApiError } from '../../utils/errors'

export function GenerateForecastModal({ open, onClose, centres, defaultMethod, defaultStartDate, onGenerated }) {
  const toast = useToast()
  const [formError, setFormError] = useState(null)

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm({
    defaultValues: {
      centre_id: '',
      start_date: defaultStartDate,
      horizon_days: 7,
      method: defaultMethod || 'COMPARABLE_DAY_AVG',
    },
  })

  useEffect(() => {
    if (open) {
      setFormError(null)
      reset({
        centre_id: '',
        start_date: defaultStartDate,
        horizon_days: 7,
        method: defaultMethod || 'COMPARABLE_DAY_AVG',
      })
    }
  }, [open, defaultMethod, defaultStartDate, reset])

  const onSubmit = async (values) => {
    setFormError(null)
    try {
      const res = await forecastsService.generate({
        centre_ids: values.centre_id ? [Number(values.centre_id)] : null,
        start_date: values.start_date || null,
        horizon_days: Number(values.horizon_days),
        method: values.method || null,
      })
      toast.success(
        `Generated ${res.forecasts?.length ?? 0} forecasts (Run #${res.run_id}). Alerts created: ${res.alerts_created}, updated: ${res.alerts_updated}.`
      )
      onGenerated(res)
      onClose()
    } catch (err) {
      setFormError(extractApiError(err).message)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Generate Milk Arrival Forecasts"
      description="Run short-horizon forecasts and automatically re-evaluate capacity risk alerts."
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" form="gen-forecast-form" loading={isSubmitting}>
            <Play className="h-3.5 w-3.5" />
            Run Forecast
          </Button>
        </>
      }
    >
      <form id="gen-forecast-form" onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <FormAlert message={formError} />

        <FormField label="Scope" htmlFor="gf-centre">
          <Select id="gf-centre" {...register('centre_id')}>
            <option value="">All active centres</option>
            {centres.map((c) => (
              <option key={c.id} value={c.id}>
                {c.centre_code} — {c.name}
              </option>
            ))}
          </Select>
        </FormField>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Start Date" htmlFor="gf-start" required error={errors.start_date?.message}>
            <Input
              id="gf-start"
              type="date"
              error={errors.start_date?.message}
              {...register('start_date', { required: 'Start date is required' })}
            />
          </FormField>

          <FormField
            label="Horizon (Days)"
            htmlFor="gf-horizon"
            required
            error={errors.horizon_days?.message}
            hint="1 to 30 days"
          >
            <Input
              id="gf-horizon"
              type="number"
              min="1"
              max="30"
              error={errors.horizon_days?.message}
              {...register('horizon_days', {
                required: 'Horizon is required',
                validate: (v) => (Number(v) >= 1 && Number(v) <= 30) || 'Must be between 1 and 30 days',
              })}
            />
          </FormField>
        </div>

        <FormField label="Forecasting Method" htmlFor="gf-method" required>
          <Select id="gf-method" {...register('method')}>
            <option value="SEASONAL_MULTI_FACTOR">Seasonal Multi-Factor (Monsoon & Weather Aware)</option>
            <option value="COMPARABLE_DAY_AVG">Comparable Day Avg</option>
            <option value="ROLLING_AVG">Rolling Avg</option>
            <option value="WEEKDAY_ADJUSTED_ROLLING">Weekday-Adjusted Rolling</option>
          </Select>
        </FormField>
      </form>
    </Modal>
  )
}
