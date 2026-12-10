import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AlertCircle, Eye, EyeOff, Lock } from 'lucide-react'
import { Button, FormField, Input } from '../../components/ui'
import { getRoleHomePath, useAuth } from '../../context/AuthContext'
import { AuthLayout } from '../../layouts/AuthLayout'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'

export function LoginPage() {
  const { login, sessionExpiredNotice, clearSessionNotice } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [showPassword, setShowPassword] = useState(false)
  const [formError, setFormError] = useState(null)

  const expired = sessionExpiredNotice || Boolean(location.state?.sessionExpired)

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({
    defaultValues: {
      email: '',
      password: '',
      remember: false,
    },
  })

  const onSubmit = async (values) => {
    setFormError(null)
    clearSessionNotice()
    try {
      const data = await login({
        email: values.email.trim(),
        password: values.password,
        remember: Boolean(values.remember),
      })

      const loggedUser = data?.user
      if (loggedUser?.must_change_password) {
        navigate('/change-password', { replace: true })
        return
      }

      const roleHome = getRoleHomePath(loggedUser?.role)
      const requestedPath = location.state?.from?.pathname
      const canUseRequested =
        requestedPath &&
        ((loggedUser?.role === 'ADMIN' && requestedPath.startsWith('/admin')) ||
          (loggedUser?.role === 'PROCUREMENT_MANAGER' && requestedPath.startsWith('/manager')) ||
          (loggedUser?.role === 'OPERATOR' && requestedPath.startsWith('/centre')))

      navigate(canUseRequested ? requestedPath : roleHome, { replace: true })
    } catch (err) {
      const parsed = extractApiError(err)
      applyServerFieldErrors(parsed.details, setError)
      setFormError(parsed.message)
    }
  }

  return (
    <AuthLayout>
      <div className="mb-6">
        <h1 className="text-xl font-bold tracking-tight text-slate-900">Sign in to MILKCAST</h1>
        <p className="mt-1 text-sm text-slate-500">
          Enter your cooperative credentials to access your workspace.
        </p>
      </div>

      {expired && !formError && (
        <div
          role="status"
          className="mb-5 flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"
        >
          <Lock className="mt-0.5 h-4 w-4 shrink-0 text-[#D69A28]" />
          <span>Your session has expired. Please sign in again to continue.</span>
        </div>
      )}

      {formError && (
        <div
          role="alert"
          className="mb-5 flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 p-3 text-xs font-medium text-red-800"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#DC5353]" />
          <span>{formError}</span>
        </div>
      )}

      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <FormField
          label="Email address"
          htmlFor="login-email"
          required
          error={errors.email?.message}
        >
          <Input
            id="login-email"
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

        <FormField
          label="Password"
          htmlFor="login-password"
          required
          error={errors.password?.message}
        >
          <div className="relative">
            <Input
              id="login-password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              placeholder="Enter your password"
              className="pr-10"
              error={errors.password?.message}
              {...register('password', {
                required: 'Password is required',
              })}
            />
            <button
              type="button"
              onClick={() => setShowPassword((s) => !s)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              className="absolute inset-y-0 right-0 flex items-center px-3 text-slate-400 hover:text-slate-600 cursor-pointer"
            >
              {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
        </FormField>

        <div className="flex items-center justify-between text-xs">
          <label className="inline-flex items-center gap-2 text-slate-600 cursor-pointer select-none">
            <input
              type="checkbox"
              className="h-4 w-4 rounded border-slate-300 text-[#159B91] focus:ring-[#159B91]"
              {...register('remember')}
            />
            <span>Keep me signed in</span>
          </label>
          <Link
            to="/forgot-password"
            className="font-medium text-[#159B91] hover:text-[#118178]"
          >
            Forgot password?
          </Link>
        </div>

        <Button type="submit" size="lg" loading={isSubmitting} className="w-full">
          Sign In
        </Button>
      </form>
    </AuthLayout>
  )
}
