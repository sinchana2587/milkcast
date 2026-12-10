import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Button, FormAlert, FormField, Input, Modal, Select, Textarea, useToast } from '../../components/ui'
import { capacityService } from '../../services/capacityService'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'

export function SnapshotModal({ open, onClose, isAdmin, centres, defaultCentreId, operatorCentre, onSaved }) {
  const toast = useToast()
  const [formError, setFormError] = useState(null)

  const {
    register,
    handleSubmit,
    reset,
    watch,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({
    defaultValues: {
      centre_id: '',
      occupied_capacity_l: '',
      unavailable_capacity_l: '0',
      installed_capacity_l: '',
      notes: '',
    },
  })

  const selectedCentreId = watch('centre_id')

  useEffect(() => {
    if (open) {
      setFormError(null)
      reset({
        centre_id: defaultCentreId ? String(defaultCentreId) : '',
        occupied_capacity_l: '',
        unavailable_capacity_l: '0',
        installed_capacity_l: '',
        notes: '',
      })
    }
  }, [open, defaultCentreId, reset])

  const selectedCentre = isAdmin
    ? centres.find((c) => String(c.id) === String(selectedCentreId))
    : operatorCentre

  const onSubmit = async (values) => {
    setFormError(null)
    const payload = {
      ...(isAdmin ? { centre_id: Number(values.centre_id) } : {}),
      occupied_capacity_l: Number(values.occupied_capacity_l),
      unavailable_capacity_l: Number(values.unavailable_capacity_l || 0),
      installed_capacity_l:
        values.installed_capacity_l !== '' ? Number(values.installed_capacity_l) : null,
      notes: values.notes.trim() || null,
    }

    try {
      const saved = await capacityService.createSnapshot(payload)
      toast.success(`Capacity snapshot saved. Available headroom: ${saved.available_capacity_l} L.`)
      onSaved(saved)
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
      title="Record Chilling Capacity Snapshot"
      description="Capture current occupied and maintenance-unavailable tank volume."
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" form="snapshot-form" loading={isSubmitting}>
            Save Snapshot
          </Button>
        </>
      }
    >
      <form id="snapshot-form" onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <FormAlert message={formError} />

        {isAdmin ? (
          <FormField label="Collection Centre" htmlFor="snap-centre" required error={errors.centre_id?.message}>
            <Select
              id="snap-centre"
              error={errors.centre_id?.message}
              {...register('centre_id', { required: 'Please select a centre' })}
            >
              <option value="">Select centre...</option>
              {centres.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.centre_code} — {c.name} ({c.installed_capacity_l} L)
                </option>
              ))}
            </Select>
          </FormField>
        ) : (
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
            Centre: <strong>{operatorCentre?.name}</strong> ({operatorCentre?.centre_code})
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField
            label="Occupied Volume (L)"
            htmlFor="snap-occ"
            required
            error={errors.occupied_capacity_l?.message}
          >
            <Input
              id="snap-occ"
              type="number"
              step="0.1"
              min="0"
              placeholder="e.g. 1200"
              error={errors.occupied_capacity_l?.message}
              {...register('occupied_capacity_l', {
                required: 'Occupied capacity is required',
                validate: (v) => Number(v) >= 0 || 'Must be >= 0',
              })}
            />
          </FormField>

          <FormField
            label="Unavailable / Maintenance (L)"
            htmlFor="snap-unavail"
            error={errors.unavailable_capacity_l?.message}
          >
            <Input
              id="snap-unavail"
              type="number"
              step="0.1"
              min="0"
              error={errors.unavailable_capacity_l?.message}
              {...register('unavailable_capacity_l', {
                validate: (v) => v === '' || Number(v) >= 0 || 'Must be >= 0',
              })}
            />
          </FormField>
        </div>

        <FormField
          label="Installed Capacity Override (L, optional)"
          htmlFor="snap-inst"
          hint={
            selectedCentre?.installed_capacity_l
              ? `Default installed capacity: ${selectedCentre.installed_capacity_l} L`
              : 'Leave blank to use centre default installed capacity'
          }
          error={errors.installed_capacity_l?.message}
        >
          <Input
            id="snap-inst"
            type="number"
            step="0.1"
            min="1"
            placeholder="Optional"
            error={errors.installed_capacity_l?.message}
            {...register('installed_capacity_l', {
              validate: (v) => v === '' || Number(v) > 0 || 'Must be > 0',
            })}
          />
        </FormField>

        <FormField label="Notes (optional)" htmlFor="snap-notes" error={errors.notes?.message}>
          <Textarea id="snap-notes" rows={2} placeholder="Tank cleaning, compressor check, etc." {...register('notes')} />
        </FormField>
      </form>
    </Modal>
  )
}
