import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router-dom'
import { AlertCircle, ArrowLeft, LogOut, ShieldAlert } from 'lucide-react'
import { Button, FormField, Input, useToast } from '../../components/ui'
import { getRoleHomePath, useAuth } from '../../context/AuthContext'
import { AuthLayout } from '../../layouts/AuthLayout'
import { authService } from '../../services/authService'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'
import { validatePasswordPolicy } from './ResetPasswordPage'

export function ChangePasswordPage() {
  const { user, logout, setUserFromTokenResponse, refreshUser } = useAuth()
  const navigate = useNavigate()
  const toast = useToast()
  const [formError, setFormError] = useState(null)

  const mustChange = Boolean(user?.must_change_password)

  const {
    register,
    handleSubmit,
    watch,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({
    defaultValues: {
      current_password: '',
      new_password: '',
      confirm_password: '',
    },
  })

  const newPassword = watch('new_password')

  const onSubmit = async (values) => {
    setFormError(null)
    try {
      const res = await authService.changePassword({
        current_password: values.current_password,
        new_password: values.new_password,
      })
      if (res?.access_token && res?.user) {
        setUserFromTokenResponse(res)
      } else {
        await refreshUser()
      }
      toast.success('Your password has been updated.')
      navigate(getRoleHomePath(user?.role), { replace: true })
    } catch (err) {
      const parsed = extractApiError(err)
      applyServerFieldErrors(parsed.details, setError)
      setFormError(parsed.message)
    }
  }

  return (
    <AuthLayout>
      <div className="mb-5">
        <h1 className="text-xl font-bold tracking-tight text-slate-900">Change Password</h1>
        <p className="mt-1 text-sm text-slate-500">
          Choose a strong password (at least 10 characters, including a letter and a digit).
        </p>
      </div>

      {mustChange && (
        <div
          role="status"
          className="mb-5 flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"
        >
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#D69A28]" />
          <span>
            You must change your temporary password before accessing your cooperative workspace.
          </span>
        </div>
      )}

      {formError && (
        <div
          role="alert"
          className="mb-4 flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 p-3 text-xs font-medium text-red-800"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#DC5353]" />
          <span>{formError}</span>
        </div>
      )}

      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <FormField
          label="Current password"
          htmlFor="cp-current"
          required
          error={errors.current_password?.message}
        >
          <Input
            id="cp-current"
            type="password"
            autoComplete="current-password"
            error={errors.current_password?.message}
            {...register('current_password', {
              required: 'Current password is required',
            })}
          />
        </FormField>

        <FormField
          label="New password"
          htmlFor="cp-new"
          required
          error={errors.new_password?.message}
        >
          <Input
            id="cp-new"
            type="password"
            autoComplete="new-password"
            error={errors.new_password?.message}
            {...register('new_password', {
              required: 'New password is required',
              validate: validatePasswordPolicy,
            })}
          />
        </FormField>

        <FormField
          label="Confirm new password"
          htmlFor="cp-confirm"
          required
          error={errors.confirm_password?.message}
        >
          <Input
            id="cp-confirm"
            type="password"
            autoComplete="new-password"
            error={errors.confirm_password?.message}
            {...register('confirm_password', {
              required: 'Please confirm your new password',
              validate: (val) => val === newPassword || 'Passwords do not match',
            })}
          />
        </FormField>

        <Button type="submit" size="lg" loading={isSubmitting} className="w-full">
          Update Password
        </Button>

        <div className="flex items-center justify-between pt-2 text-xs">
          {!mustChange ? (
            <button
              type="button"
              onClick={() => navigate(getRoleHomePath(user?.role))}
              className="inline-flex items-center gap-1 font-medium text-slate-600 hover:text-[#159B91] cursor-pointer"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to workspace
            </button>
          ) : (
            <span />
          )}

          <button
            type="button"
            onClick={logout}
            className="inline-flex items-center gap-1 font-medium text-slate-500 hover:text-[#DC5353] cursor-pointer"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>
      </form>
    </AuthLayout>
  )
}
