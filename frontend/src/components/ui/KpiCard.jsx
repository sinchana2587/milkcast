const TONE_BORDER = {
  default: 'border-slate-200/90',
  teal: 'border-l-4 border-l-[#159B91] border-slate-200/90',
  amber: 'border-l-4 border-l-[#D69A28] border-slate-200/90',
  red: 'border-l-4 border-l-[#DC5353] border-slate-200/90',
  green: 'border-l-4 border-l-[#16A36A] border-slate-200/90',
}

const ICON_BG = {
  default: 'bg-slate-100 text-slate-600',
  teal: 'bg-[#E6F6F4] text-[#159B91]',
  amber: 'bg-amber-50 text-[#D69A28]',
  red: 'bg-red-50 text-[#DC5353]',
  green: 'bg-emerald-50 text-[#16A36A]',
}

export function KpiCard({
  label,
  value,
  subtitle,
  icon: Icon,
  tone = 'default',
  loading = false,
}) {
  return (
    <div
      className={`rounded-xl border bg-white p-4 shadow-2xs transition-colors ${TONE_BORDER[tone] || TONE_BORDER.default}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
          {loading ? (
            <div className="mt-2 h-7 w-24 animate-pulse rounded bg-slate-200" />
          ) : (
            <p className="mt-1.5 text-xl font-bold tracking-tight text-slate-900 tabular-nums">
              {value ?? '—'}
            </p>
          )}
          {subtitle && (
            <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
          )}
        </div>
        {Icon && (
          <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${ICON_BG[tone] || ICON_BG.default}`}>
            <Icon className="h-5 w-5" />
          </div>
        )}
      </div>
    </div>
  )
}
