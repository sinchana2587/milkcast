import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Button, FormAlert, FormField, Input, Modal, Select, useToast } from '../../components/ui'
import { usersService } from '../../services/usersService'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'
import { validatePasswordPolicy } from '../auth/ResetPasswordPage'

const EMPTY_VALUES = {
  name: '',
  email: '',
  phone: '',
  role: 'OPERATOR',
  temporary_password: '',
  centre_id: '',
}

export function UserFormModal({ open, onClose, initialUser, centres, onSaved }) {
  const toast = useToast()
  const isEdit = Boolean(initialUser)
  const [formError, setFormError] = useState(null)

  const {
    register,
    handleSubmit,
    reset,
    watch,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ defaultValues: EMPTY_VALUES })

  const selectedRole = watch('role')

  useEffect(() => {
    if (!open) return
    setFormError(null)
    reset(
      initialUser
        ? {
            name: initialUser.name || '',
            email: initialUser.email || '',
            phone: initialUser.phone || '',
            role: initialUser.role || 'OPERATOR',
            temporary_password: '',
            centre_id: initialUser.centre_id ? String(initialUser.centre_id) : '',
          }
        : EMPTY_VALUES
    )
  }, [open, initialUser, reset])

  const onSubmit = async (values) => {
    setFormError(null)
    try {
      if (isEdit) {
        await usersService.updateUser(initialUser.id, {
          name: values.name.trim(),
          email: values.email.trim(),
          phone: values.phone.trim() || null,
        })
        toast.success('User profile updated.')
      } else {
        await usersService.createUser({
          name: values.name.trim(),
          email: values.email.trim(),
          phone: values.phone.trim() || null,
          role: values.role || 'OPERATOR',
          temporary_password: values.temporary_password,
          centre_id:
            values.role === 'OPERATOR' && values.centre_id ? Number(values.centre_id) : null,
        })
        toast.success('User account created. They must change their password on first sign in.')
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
      title={isEdit ? `Edit User — ${initialUser.name}` : 'Create User Account'}
      description={
        isEdit
          ? 'Update account name, email, and contact number.'
          : 'New accounts receive a temporary password and must reset it on first login.'
      }
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" form="user-form" loading={isSubmitting}>
            {isEdit ? 'Save Changes' : 'Create User'}
          </Button>
        </>
      }
    >
      <form id="user-form" onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <FormAlert message={formError} />

        <FormField label="Full Name" htmlFor="u-name" required error={errors.name?.message}>
          <Input
            id="u-name"
            placeholder="e.g. Rajesh Patel"
            error={errors.name?.message}
            {...register('name', {
              required: 'Full name is required',
              minLength: { value: 2, message: 'Minimum 2 characters' },
            })}
          />
        </FormField>

        <FormField label="Email Address" htmlFor="u-email" required error={errors.email?.message}>
          <Input
            id="u-email"
            type="email"
            placeholder="operator@cooperative.coop"
            error={errors.email?.message}
            {...register('email', { required: 'Email is required' })}
          />
        </FormField>

        <FormField label="Phone (optional)" htmlFor="u-phone" error={errors.phone?.message}>
          <Input id="u-phone" placeholder="+91 98765 43210" {...register('phone')} />
        </FormField>

        {!isEdit && (
          <>
            <FormField label="Account Role" htmlFor="u-role" required>
              <Select id="u-role" {...register('role')}>
                <option value="OPERATOR">Collection Centre Operator</option>
                <option value="PROCUREMENT_MANAGER">Procurement / Operations Manager</option>
              </Select>
            </FormField>

            <FormField
              label="Temporary Password"
              htmlFor="u-pwd"
              required
              error={errors.temporary_password?.message}
              hint="Minimum 10 characters with at least one letter and one digit."
            >
              <Input
                id="u-pwd"
                type="password"
                error={errors.temporary_password?.message}
                {...register('temporary_password', {
                  required: 'Temporary password is required',
                  validate: validatePasswordPolicy,
                })}
              />
            </FormField>

            {selectedRole === 'OPERATOR' && (
              <FormField label="Assign Collection Centre" htmlFor="u-centre">
                <Select id="u-centre" {...register('centre_id')}>
                  <option value="">Unassigned</option>
                  {centres.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.centre_code} — {c.name}
                    </option>
                  ))}
                </Select>
              </FormField>
            )}
          </>
        )}
      </form>
    </Modal>
  )
}
