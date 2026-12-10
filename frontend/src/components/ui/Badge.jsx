const BADGE_STYLES = {
  neutral: 'bg-slate-100 text-slate-700 border-slate-200',
  teal: 'bg-[#E6F6F4] text-[#0F766E] border-[#B2E5DF]',
  green: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  amber: 'bg-amber-50 text-amber-800 border-amber-200',
  orange: 'bg-orange-50 text-orange-800 border-orange-200',
  red: 'bg-red-50 text-red-700 border-red-200',
  navy: 'bg-slate-800 text-white border-slate-800',
}

export function Badge({ children, tone = 'neutral', className = '' }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${BADGE_STYLES[tone] || BADGE_STYLES.neutral} ${className}`}
    >
      {children}
    </span>
  )
}
