import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Button, FormAlert, FormField, Input, Modal, Select, useToast } from '../../components/ui'
import { forecastsService } from '../../services/forecastsService'
import { extractApiError } from '../../utils/errors'
import { formatMethod } from '../../utils/formatters'

const BACKTEST_METHODS = [
  'SEASONAL_MULTI_FACTOR',
  'COMPARABLE_DAY_AVG',
  'ROLLING_AVG',
  'WEEKDAY_ADJUSTED_ROLLING',
  'RANDOM_FOREST',
]

export function EvaluateModelsModal({ open, onClose, centres, defaultStart, defaultEnd, onEvaluated }) {
  const toast = useToast()
  const [formError, setFormError] = useState(null)
  const [methods, setMethods] = useState(BACKTEST_METHODS)

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm({
    defaultValues: {
      centre_id: '',
      start_date: defaultStart,
      end_date: defaultEnd,
    },
  })

  useEffect(() => {
    if (open) {
      setFormError(null)
      reset({ centre_id: '', start_date: defaultStart, end_date: defaultEnd })
    }
  }, [open, defaultStart, defaultEnd, reset])

  const toggleMethod = (m) => {
    setMethods((prev) => (prev.includes(m) ? prev.filter((x) => x !== m) : [...prev, m]))
  }

  const onSubmit = async (values) => {
    if (methods.length === 0) {
      setFormError('Select at least one forecasting method to evaluate.')
      return
    }
    setFormError(null)
    try {
      const res = await forecastsService.evaluate({
        start_date: values.start_date,
        end_date: values.end_date,
        centre_ids: values.centre_id ? [Number(values.centre_id)] : null,
        methods,
      })
      toast.success(`Backtest evaluation completed (${res.results?.length ?? 0} model results).`)
      onEvaluated(res)
      onClose()
    } catch (err) {
      setFormError(extractApiError(err).message)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Run Model Backtest Evaluation"
      description="Compare forecasting accuracy (MAE, WAPE, Bias) over a historical date range."
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" form="eval-forecast-form" loading={isSubmitting}>
            Run Evaluation
          </Button>
        </>
      }
    >
      <form id="eval-forecast-form" onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <FormAlert message={formError} />

        <FormField label="Centre Scope" htmlFor="ev-centre">
          <Select id="ev-centre" {...register('centre_id')}>
            <option value="">All active centres</option>
            {centres.map((c) => (
              <option key={c.id} value={c.id}>
                {c.centre_code} — {c.name}
              </option>
            ))}
          </Select>
        </FormField>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Start Date" htmlFor="ev-start" required error={errors.start_date?.message}>
            <Input
              id="ev-start"
              type="date"
              error={errors.start_date?.message}
              {...register('start_date', { required: 'Start date is required' })}
            />
          </FormField>
          <FormField label="End Date" htmlFor="ev-end" required error={errors.end_date?.message}>
            <Input
              id="ev-end"
              type="date"
              error={errors.end_date?.message}
              {...register('end_date', { required: 'End date is required' })}
            />
          </FormField>
        </div>

        <div className="space-y-2">
          <p className="text-xs font-semibold text-slate-700">Methods to Compare</p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {BACKTEST_METHODS.map((m) => (
              <label key={m} className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs cursor-pointer hover:bg-slate-50">
                <input
                  type="checkbox"
                  checked={methods.includes(m)}
                  onChange={() => toggleMethod(m)}
                  className="h-4 w-4 rounded border-slate-300 text-[#159B91]"
                />
                <span>{formatMethod(m)}</span>
              </label>
            ))}
          </div>
        </div>
      </form>
    </Modal>
  )
}
