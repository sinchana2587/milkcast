import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'
import { KeyRound, Save } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardDescription,
  CardHeader,
  CardTitle,
  FormField,
  Input,
  PageHeader,
  useToast,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { authService } from '../../services/authService'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'

export function ProfilePage() {
  const { user, updateUserLocal } = useAuth()
  const { fmtDateTime } = useSettings()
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
      name: user?.name || '',
      phone: user?.phone || '',
    },
  })

  useEffect(() => {
    if (user) {
      reset({
        name: user.name || '',
        phone: user.phone || '',
      })
    }
  }, [user, reset])

  const onSubmit = async (values) => {
    setFormError(null)
    try {
      const updated = await authService.updateMe({
        name: values.name.trim(),
        phone: values.phone.trim() || null,
      })
      updateUserLocal(updated)
      toast.success('Profile updated.')
    } catch (err) {
      const parsed = extractApiError(err)
      applyServerFieldErrors(parsed.details, setError)
      setFormError(parsed.message)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="My Profile"
        subtitle="Manage your personal contact details and security credentials."
        breadcrumbs={[{ label: 'My Dashboard', to: '/centre' }, { label: 'My Profile' }]}
        actions={
          <Link to="/change-password">
            <Button variant="outline" size="sm">
              <KeyRound className="h-4 w-4" />
              Change Password
            </Button>
          </Link>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle>Personal Details</CardTitle>
            <CardDescription>Update your display name and phone number</CardDescription>
          </CardHeader>
          <CardBody>
            {formError && (
              <div role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-xs font-medium text-red-800">
                {formError}
              </div>
            )}
            <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
              <FormField label="Full Name" htmlFor="prof-name" required error={errors.name?.message}>
                <Input
                  id="prof-name"
                  error={errors.name?.message}
                  {...register('name', {
                    required: 'Name is required',
                    minLength: { value: 2, message: 'Minimum 2 characters' },
                  })}
                />
              </FormField>

              <FormField label="Email Address" htmlFor="prof-email">
                <Input id="prof-email" value={user?.email || ''} disabled />
              </FormField>

              <FormField label="Phone Number" htmlFor="prof-phone" error={errors.phone?.message}>
                <Input id="prof-phone" placeholder="+91 98765 43210" {...register('phone')} />
              </FormField>

              <Button type="submit" loading={isSubmitting}>
                <Save className="h-4 w-4" />
                Save Profile
              </Button>
            </form>
          </CardBody>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Assignment & Account Info</CardTitle>
          </CardHeader>
          <CardBody className="space-y-4 text-xs">
            <div>
              <p className="text-slate-500">Role</p>
              <div className="mt-1">
                <Badge tone="teal">{user?.role}</Badge>
              </div>
            </div>
            <div>
              <p className="text-slate-500">Organization</p>
              <p className="mt-0.5 font-semibold text-slate-900">
                {user?.organization?.name} ({user?.organization?.code})
              </p>
            </div>
            <div>
              <p className="text-slate-500">Assigned Collection Centre</p>
              {user?.centre ? (
                <p className="mt-0.5 font-semibold text-slate-900">
                  {user.centre.name} ({user.centre.centre_code})
                </p>
              ) : (
                <p className="mt-0.5 text-slate-500">Not assigned to a centre</p>
              )}
            </div>
            <div>
              <p className="text-slate-500">Last Sign In</p>
              <p className="mt-0.5 font-medium text-slate-800">{fmtDateTime(user?.last_login_at)}</p>
            </div>
          </CardBody>
        </Card>
      </div>
    </div>
  )
}
