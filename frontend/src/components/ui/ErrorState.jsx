import { AlertCircle, RefreshCw, WifiOff } from 'lucide-react'
import { Button } from './Button'

export function ErrorState({
  error,
  title,
  onRetry,
  className = '',
}) {
  const isNetwork = error?.isNetworkError || error?.code === 'NETWORK_ERROR'
  const isRateLimited = error?.code === 'RATE_LIMITED'
  const isDbDown = error?.code === 'DATABASE_UNAVAILABLE'

  const resolvedTitle =
    title ||
    (isNetwork
      ? 'Connection Error'
      : isRateLimited
      ? 'Rate Limit Reached'
      : isDbDown
      ? 'Service Temporarily Unavailable'
      : 'Failed to Load Data')

  const message =
    typeof error === 'string'
      ? error
      : error?.message || 'An unexpected error occurred while loading this view.'

  const Icon = isNetwork ? WifiOff : AlertCircle

  return (
    <div
      role="alert"
      className={`flex flex-col items-center justify-center rounded-xl border border-red-200 bg-red-50/60 px-6 py-10 text-center ${className}`}
    >
      <div className="flex h-11 w-11 items-center justify-center rounded-full bg-red-100 text-[#DC5353]">
        <Icon className="h-5 w-5" />
      </div>
      <h3 className="mt-3 text-sm font-semibold text-slate-900">{resolvedTitle}</h3>
      <p className="mt-1 max-w-md text-xs text-slate-600">{message}</p>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry} className="mt-4">
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </Button>
      )}
    </div>
  )
}
