import { forwardRef, useId } from 'react'
import { ChevronDown } from 'lucide-react'

export function FormField({ label, htmlFor, error, hint, required = false, children, className = '' }) {
  const errorId = htmlFor ? `${htmlFor}-error` : undefined
  return (
    <div className={`space-y-1.5 ${className}`}>
      {label && (
        <label
          htmlFor={htmlFor}
          className="block text-xs font-semibold text-slate-700"
        >
          {label}
          {required && <span className="ml-0.5 text-[#DC5353]">*</span>}
        </label>
      )}
      {children}
      {error ? (
        <p id={errorId} role="alert" className="text-xs font-medium text-[#DC5353]">
          {error}
        </p>
      ) : hint ? (
        <p className="text-xs text-slate-500">{hint}</p>
      ) : null}
    </div>
  )
}

const controlBase =
  'w-full rounded-lg border bg-white px-3 py-2 text-sm leading-5 text-slate-900 placeholder:text-slate-400 transition-colors focus:outline-none focus:ring-2 focus:ring-offset-0 disabled:bg-slate-50 disabled:text-slate-500'

export const Input = forwardRef(function Input(
  { id, error, className = '', ...props },
  ref
) {
  const autoId = useId()
  const fieldId = id || autoId
  return (
    <input
      ref={ref}
      id={fieldId}
      aria-invalid={error ? 'true' : undefined}
      aria-describedby={error ? `${fieldId}-error` : undefined}
      className={`block ${controlBase} ${
        error
          ? 'border-[#DC5353] focus:border-[#DC5353] focus:ring-red-200'
          : 'border-slate-300 focus:border-[#159B91] focus:ring-[#159B91]/20'
      } ${className}`}
      {...props}
    />
  )
})

export const Textarea = forwardRef(function Textarea(
  { id, error, className = '', rows = 3, ...props },
  ref
) {
  const autoId = useId()
  const fieldId = id || autoId
  return (
    <textarea
      ref={ref}
      id={fieldId}
      rows={rows}
      aria-invalid={error ? 'true' : undefined}
      aria-describedby={error ? `${fieldId}-error` : undefined}
      className={`block ${controlBase} ${
        error
          ? 'border-[#DC5353] focus:border-[#DC5353] focus:ring-red-200'
          : 'border-slate-300 focus:border-[#159B91] focus:ring-[#159B91]/20'
      } ${className}`}
      {...props}
    />
  )
})

export const Select = forwardRef(function Select(
  { id, error, className = '', children, ...props },
  ref
) {
  const autoId = useId()
  const fieldId = id || autoId
  return (
    <div className="relative">
      <select
        ref={ref}
        id={fieldId}
        aria-invalid={error ? 'true' : undefined}
        aria-describedby={error ? `${fieldId}-error` : undefined}
        className={`mc-select ${controlBase} appearance-none pr-9 ${
          error
            ? 'border-[#DC5353] focus:border-[#DC5353] focus:ring-red-200'
            : 'border-slate-300 focus:border-[#159B91] focus:ring-[#159B91]/20'
        } ${className}`}
        {...props}
      >
        {children}
      </select>
      <ChevronDown
        aria-hidden="true"
        className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
      />
    </div>
  )
})
