import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'
import { AlertCircle, ArrowLeft, CheckCircle2 } from 'lucide-react'
import { Button, FormField, Input } from '../../components/ui'
import { AuthLayout } from '../../layouts/AuthLayout'
import { authService } from '../../services/authService'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'

export function ForgotPasswordPage() {
  const [serverMessage, setServerMessage] = useState(null)
  const [formError, setFormError] = useState(null)

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({
    defaultValues: { email: '' },
  })

  const onSubmit = async (values) => {
    setFormError(null)
    try {
      const res = await authService.forgotPassword({ email: values.email.trim() })
      setServerMessage(
        res?.message || 'If an account matches that email, password reset instructions have been sent.'
      )
    } catch (err) {
      const parsed = extractApiError(err)
      applyServerFieldErrors(parsed.details, setError)
      setFormError(parsed.message)
    }
  }

  return (
    <AuthLayout>
      <div className="mb-6">
        <h1 className="text-xl font-bold tracking-tight text-slate-900">Reset your password</h1>
        <p className="mt-1 text-sm text-slate-500">
          Enter your account email and we will send a single-use reset link.
        </p>
      </div>

      {serverMessage ? (
        <div className="space-y-5">
          <div className="flex items-start gap-2.5 rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-xs text-emerald-900">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#16A36A]" />
            <span>{serverMessage}</span>
          </div>
          <Link
            to="/login"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-[#159B91] hover:text-[#118178]"
          >
            <ArrowLeft className="h-4 w-4" />
            Return to sign in
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
          {formError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 p-3 text-xs font-medium text-red-800"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#DC5353]" />
              <span>{formError}</span>
            </div>
          )}

          <FormField label="Email address" htmlFor="forgot-email" required error={errors.email?.message}>
            <Input
              id="forgot-email"
              type="email"
              autoComplete="email"
              placeholder="name@cooperative.coop"
              error={errors.email?.message}
              {...register('email', {
                required: 'Email address is required',
                pattern: {
                  value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
                  message: 'Enter a valid email address',
                },
              })}
            />
          </FormField>

          <Button type="submit" size="lg" loading={isSubmitting} className="w-full">
            Send Reset Instructions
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
      )}
    </AuthLayout>
  )
}
