export function LogoMark({ className = 'h-8 w-8' }) {
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <rect width="36" height="36" rx="9" fill="#159B91" />
      <path
        d="M18 6.5C18 6.5 10.5 15.1 10.5 20.6C10.5 24.74 13.86 28 18 28C22.14 28 25.5 24.74 25.5 20.6C25.5 15.1 18 6.5 18 6.5Z"
        fill="#FFFFFF"
        fillOpacity="0.96"
      />
      <path
        d="M13.2 21.4L16.3 18.2L18.9 20.3L22.8 15.7"
        stroke="#14283D"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="22.8" cy="15.7" r="1.4" fill="#159B91" />
    </svg>
  )
}

export function MilkcastLogo({ variant = 'light', compact = false }) {
  const titleColor = variant === 'dark' ? 'text-white' : 'text-[#14283D]'
  const subColor = variant === 'dark' ? 'text-slate-300' : 'text-slate-500'

  return (
    <div className="flex items-center gap-2.5 select-none">
      <LogoMark className="h-9 w-9 shrink-0" />
      {!compact && (
        <div className="leading-tight">
          <div className={`text-[15px] font-bold tracking-tight ${titleColor}`}>MILKCAST</div>
          <div className={`text-[10px] font-medium uppercase tracking-wider ${subColor}`}>
            Chilling Intelligence
          </div>
        </div>
      )}
    </div>
  )
}
