import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Button, FormAlert, FormField, Input, Modal, Textarea, useToast } from '../../components/ui'
import { collectionsService } from '../../services/collectionsService'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'

export function CorrectCollectionModal({ open, onClose, record, onCorrected }) {
  const toast = useToast()
  const [formError, setFormError] = useState(null)

  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({
    defaultValues: {
      quantity_l: '',
      farmer_count: '',
      notes: '',
      reason: '',
    },
  })

  useEffect(() => {
    if (open && record) {
      setFormError(null)
      reset({
        quantity_l: record.quantity_l ?? '',
        farmer_count: record.farmer_count ?? '',
        notes: record.notes || '',
        reason: '',
      })
    }
  }, [open, record, reset])

  const onSubmit = async (values) => {
    setFormError(null)
    try {
      const updated = await collectionsService.correctCollection(record.id, {
        quantity_l: Number(values.quantity_l),
        farmer_count: values.farmer_count !== '' ? Number(values.farmer_count) : null,
        notes: values.notes.trim() || null,
        reason: values.reason.trim(),
      })
      toast.success('Collection correction saved to audit trail.')
      onCorrected(updated)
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
      title="Correct Milk Collection Entry"
      description="Corrections are permanently logged with before/after values and reason."
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" form="correct-collection-form" loading={isSubmitting}>
            Save Correction
          </Button>
        </>
      }
    >
      <form id="correct-collection-form" onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <FormAlert message={formError} />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Quantity (L)" htmlFor="corr-qty" required error={errors.quantity_l?.message}>
            <Input
              id="corr-qty"
              type="number"
              step="0.1"
              min="0"
              error={errors.quantity_l?.message}
              {...register('quantity_l', {
                required: 'Quantity is required',
                validate: (v) => Number(v) >= 0 || 'Must be non-negative',
              })}
            />
          </FormField>

          <FormField label="Farmer Count" htmlFor="corr-farmers" error={errors.farmer_count?.message}>
            <Input
              id="corr-farmers"
              type="number"
              min="0"
              step="1"
              error={errors.farmer_count?.message}
              {...register('farmer_count')}
            />
          </FormField>
        </div>

        <FormField label="Notes" htmlFor="corr-notes" error={errors.notes?.message}>
          <Textarea id="corr-notes" rows={2} {...register('notes')} />
        </FormField>

        <FormField
          label="Correction Reason"
          htmlFor="corr-reason"
          required
          error={errors.reason?.message}
          hint="Minimum 5 characters explaining why this entry is being adjusted."
        >
          <Textarea
            id="corr-reason"
            rows={2}
            placeholder="e.g. Weighbridge calibration adjustment after shift close"
            error={errors.reason?.message}
            {...register('reason', {
              required: 'A correction reason is required',
              minLength: { value: 5, message: 'Reason must be at least 5 characters' },
            })}
          />
        </FormField>
      </form>
    </Modal>
  )
}
