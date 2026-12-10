import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Button, FormAlert, FormField, Input, Modal, Select, useToast } from '../../components/ui'
import { centresService } from '../../services/centresService'
import { planningService } from '../../services/planningService'
import { societiesService } from '../../services/societiesService'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'

const EMPTY_CENTRE = {
  centre_code: '',
  name: '',
  society_id: '',
  processing_plant_id: '',
  route_name: '',
  daily_collection_limit_l: '',
  location: '',
  district: '',
  state: '',
  installed_capacity_l: '',
  latitude: '',
  longitude: '',
  is_active: true,
}

export function CentreFormModal({ open, onClose, initialCentre, onSaved }) {
  const toast = useToast()
  const isEdit = Boolean(initialCentre)
  const [formError, setFormError] = useState(null)
  const [societies, setSocieties] = useState([])
  const [plants, setPlants] = useState([])

  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ defaultValues: EMPTY_CENTRE })

  useEffect(() => {
    if (!open) return
    societiesService.list({ page_size: 100 }).then((r) => setSocieties(r?.items || [])).catch(() => {})
    planningService.listPlants().then((r) => setPlants(r?.items || [])).catch(() => {})
    setFormError(null)
    reset(
      initialCentre
        ? {
            centre_code: initialCentre.centre_code || '',
            name: initialCentre.name || '',
            society_id: initialCentre.society_id ? String(initialCentre.society_id) : '',
            processing_plant_id: initialCentre.processing_plant_id ? String(initialCentre.processing_plant_id) : '',
            route_name: initialCentre.route_name || '',
            daily_collection_limit_l: initialCentre.daily_collection_limit_l ?? '',
            location: initialCentre.location || '',
            district: initialCentre.district || '',
            state: initialCentre.state || '',
            installed_capacity_l: initialCentre.installed_capacity_l ?? '',
            latitude: initialCentre.latitude ?? '',
            longitude: initialCentre.longitude ?? '',
            is_active: initialCentre.is_active ?? true,
          }
        : EMPTY_CENTRE
    )
  }, [open, initialCentre, reset])

  const onSubmit = async (values) => {
    setFormError(null)
    const payload = {
      centre_code: values.centre_code.trim().toUpperCase(),
      name: values.name.trim(),
      society_id: values.society_id ? Number(values.society_id) : null,
      processing_plant_id: values.processing_plant_id ? Number(values.processing_plant_id) : null,
      route_name: values.route_name.trim() || null,
      daily_collection_limit_l:
        values.daily_collection_limit_l !== '' ? Number(values.daily_collection_limit_l) : null,
      location: values.location.trim() || null,
      district: values.district.trim() || null,
      state: values.state.trim() || null,
      installed_capacity_l: Number(values.installed_capacity_l),
      latitude: values.latitude !== '' ? Number(values.latitude) : null,
      longitude: values.longitude !== '' ? Number(values.longitude) : null,
      ...(isEdit ? {} : { is_active: Boolean(values.is_active) }),
    }

    try {
      const saved = isEdit
        ? await centresService.updateCentre(initialCentre.id, payload)
        : await centresService.createCentre(payload)
      toast.success(isEdit ? 'Collection centre updated.' : 'Collection centre created.')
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
      title={isEdit ? `Edit Centre — ${initialCentre.centre_code}` : 'New Collection Centre'}
      description="Configure milk chilling centre metadata and installed tank capacity."
      size="lg"
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" form="centre-form" loading={isSubmitting}>
            {isEdit ? 'Save Changes' : 'Create Centre'}
          </Button>
        </>
      }
    >
      <form id="centre-form" onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <FormAlert message={formError} />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField
            label="Centre Code"
            htmlFor="centre-code"
            required
            error={errors.centre_code?.message}
            hint="Alphanumeric, hyphens or underscores (auto-uppercased)"
          >
            <Input
              id="centre-code"
              placeholder="e.g. CC-NORTH-01"
              error={errors.centre_code?.message}
              {...register('centre_code', {
                required: 'Centre code is required',
                minLength: { value: 2, message: 'Minimum 2 characters' },
                pattern: {
                  value: /^[A-Za-z0-9][A-Za-z0-9_-]*$/,
                  message: 'Must start with letter/number and contain only A-Z, 0-9, _ or -',
                },
              })}
            />
          </FormField>

          <FormField label="Centre Name" htmlFor="centre-name" required error={errors.name?.message}>
            <Input
              id="centre-name"
              placeholder="e.g. Anandpur Chilling Unit"
              error={errors.name?.message}
              {...register('name', {
                required: 'Centre name is required',
                minLength: { value: 2, message: 'Minimum 2 characters' },
              })}
            />
          </FormField>

          <FormField
            label="Installed Capacity (L)"
            htmlFor="centre-capacity"
            required
            error={errors.installed_capacity_l?.message}
          >
            <Input
              id="centre-capacity"
              type="number"
              step="any"
              min="1"
              placeholder="5000"
              error={errors.installed_capacity_l?.message}
              {...register('installed_capacity_l', {
                required: 'Installed capacity is required',
                validate: (v) => (Number(v) > 0 && Number(v) <= 10000000) || 'Must be > 0 and <= 10,000,000 L',
              })}
            />
          </FormField>

          <FormField label="Location / Village" htmlFor="centre-location" error={errors.location?.message}>
            <Input id="centre-location" placeholder="Highway Road, Sector 4" {...register('location')} />
          </FormField>

          <FormField label="District" htmlFor="centre-district" error={errors.district?.message}>
            <Input id="centre-district" placeholder="District" {...register('district')} />
          </FormField>

          <FormField label="State / Region" htmlFor="centre-state" error={errors.state?.message}>
            <Input id="centre-state" placeholder="State" {...register('state')} />
          </FormField>

          <FormField label="Latitude (optional)" htmlFor="centre-lat" error={errors.latitude?.message}>
            <Input
              id="centre-lat"
              type="number"
              step="any"
              placeholder="22.5645"
              error={errors.latitude?.message}
              {...register('latitude', {
                validate: (v) => v === '' || (Number(v) >= -90 && Number(v) <= 90) || 'Must be between -90 and 90',
              })}
            />
          </FormField>

          <FormField label="Longitude (optional)" htmlFor="centre-lng" error={errors.longitude?.message}>
            <Input
              id="centre-lng"
              type="number"
              step="any"
              placeholder="72.9289"
              error={errors.longitude?.message}
              {...register('longitude', {
                validate: (v) => v === '' || (Number(v) >= -180 && Number(v) <= 180) || 'Must be between -180 and 180',
              })}
            />
          </FormField>

          <FormField label="Village Society (optional)" htmlFor="centre-society">
            <Select id="centre-society" {...register('society_id')}>
              <option value="">Direct / Unassigned</option>
              {societies.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.society_code} — {s.name}
                </option>
              ))}
            </Select>
          </FormField>

          <FormField label="Processing Plant (optional)" htmlFor="centre-plant">
            <Select id="centre-plant" {...register('processing_plant_id')}>
              <option value="">Unassigned</option>
              {plants.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.plant_code} — {p.name}
                </option>
              ))}
            </Select>
          </FormField>

          <FormField label="Transport Route (optional)" htmlFor="centre-route">
            <Input id="centre-route" placeholder="e.g. Route-N1" {...register('route_name')} />
          </FormField>

          <FormField label="Daily Procurement Limit (L, optional)" htmlFor="centre-limit">
            <Input
              id="centre-limit"
              type="number"
              min="1"
              step="any"
              placeholder="e.g. 60000"
              {...register('daily_collection_limit_l')}
            />
          </FormField>
        </div>

        {!isEdit && (
          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              className="h-4 w-4 rounded border-slate-300 text-[#159B91] focus:ring-[#159B91]"
              {...register('is_active')}
            />
            <span>Centre is active immediately</span>
          </label>
        )}
      </form>
    </Modal>
  )
}
