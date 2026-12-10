import { Loader2 } from 'lucide-react'

export function Spinner({ size = 'md', className = '' }) {
  const sizeClass =
    size === 'sm' ? 'h-4 w-4' : size === 'lg' ? 'h-8 w-8' : 'h-6 w-6'
  return <Loader2 className={`animate-spin text-[#159B91] ${sizeClass} ${className}`} />
}

export function Skeleton({ className = 'h-4 w-full' }) {
  return <div className={`animate-pulse rounded bg-slate-200 ${className}`} />
}

export function PageLoader({ label = 'Loading workspace...' }) {
  return (
    <div className="flex min-h-[260px] flex-col items-center justify-center gap-3 py-12 text-slate-500">
      <Spinner size="lg" />
      <p className="text-xs font-medium">{label}</p>
    </div>
  )
}
