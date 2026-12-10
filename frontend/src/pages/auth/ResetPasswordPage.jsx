import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertCircle, ArrowLeft } from 'lucide-react'
import { Button, FormField, Input, useToast } from '../../components/ui'
import { AuthLayout } from '../../layouts/AuthLayout'
import { authService } from '../../services/authService'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'

export function validatePasswordPolicy(value) {
  if (!value || value.length < 10) return 'Password must be at least 10 characters'
  if (!/[A-Za-z]/.test(value)) return 'Password must include at least one letter'
  if (!/\d/.test(value)) return 'Password must include at least one digit'
  return true
}

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [formError, setFormError] = useState(null)

  const initialToken = searchParams.get('token') || ''

  const {
    register,
    handleSubmit,
    watch,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({
    defaultValues: {
      token: initialToken,
      new_password: '',
      confirm_password: '',
    },
  })

  const newPassword = watch('new_password')

  const onSubmit = async (values) => {
    setFormError(null)
    try {
      const res = await authService.resetPassword({
        token: values.token.trim(),
        new_password: values.new_password,
      })
      toast.success(res?.message || 'Password has been reset. You can now sign in.')
      navigate('/login', { replace: true })
    } catch (err) {
      const parsed = extractApiError(err)
      applyServerFieldErrors(parsed.details, setError)
      setFormError(parsed.message)
    }
  }

  return (
    <AuthLayout>
      <div className="mb-6">
        <h1 className="text-xl font-bold tracking-tight text-slate-900">Set a new password</h1>
        <p className="mt-1 text-sm text-slate-500">
          Minimum 10 characters with at least one letter and one digit.
        </p>
      </div>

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
        {!initialToken && (
          <FormField label="Reset token" htmlFor="reset-token" required error={errors.token?.message}>
            <Input
              id="reset-token"
              type="text"
              placeholder="Paste your reset token"
              error={errors.token?.message}
              {...register('token', {
                required: 'Reset token is required',
                minLength: { value: 20, message: 'Reset token appears too short' },
              })}
            />
          </FormField>
        )}

        <FormField label="New password" htmlFor="reset-new-password" required error={errors.new_password?.message}>
          <Input
            id="reset-new-password"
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
          htmlFor="reset-confirm-password"
          required
          error={errors.confirm_password?.message}
        >
          <Input
            id="reset-confirm-password"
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
          Reset Password
        </Button>

        <div className="pt-2 text-center">
          <Link
            to="/login"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-[#159B91]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to sign in
          </Link>
        </div>
      </form>
    </AuthLayout>
  )
}
