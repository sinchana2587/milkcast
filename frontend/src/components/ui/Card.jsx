export function Card({ children, className = '' }) {
  return (
    <div className={`rounded-xl border border-slate-200/90 bg-white shadow-2xs ${className}`}>
      {children}
    </div>
  )
}

export function CardHeader({ children, className = '', action }) {
  return (
    <div className={`flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4 ${className}`}>
      <div>{children}</div>
      {action && <div className="flex items-center gap-2">{action}</div>}
    </div>
  )
}

export function CardTitle({ children, className = '' }) {
  return <h2 className={`text-base font-semibold text-slate-900 ${className}`}>{children}</h2>
}

export function CardDescription({ children, className = '' }) {
  return <p className={`mt-0.5 text-xs text-slate-500 ${className}`}>{children}</p>
}

export function CardBody({ children, className = '' }) {
  return <div className={`p-5 ${className}`}>{children}</div>
}
