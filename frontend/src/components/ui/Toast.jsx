import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react'

const ToastContext = createContext(null)

const TYPE_STYLES = {
  success: {
    container: 'border-emerald-200 bg-white text-slate-900',
    icon: <CheckCircle2 className="h-5 w-5 text-[#16A36A] shrink-0" />,
  },
  error: {
    container: 'border-red-200 bg-white text-slate-900',
    icon: <XCircle className="h-5 w-5 text-[#DC5353] shrink-0" />,
  },
  warning: {
    container: 'border-amber-200 bg-white text-slate-900',
    icon: <AlertTriangle className="h-5 w-5 text-[#D69A28] shrink-0" />,
  },
  info: {
    container: 'border-teal-200 bg-white text-slate-900',
    icon: <Info className="h-5 w-5 text-[#159B91] shrink-0" />,
  },
}

let toastIdSeq = 1

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const dismiss = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const push = useCallback(
    (type, message, title) => {
      const id = toastIdSeq++
      setToasts((prev) => [...prev.slice(-4), { id, type, message, title }])
      setTimeout(() => dismiss(id), type === 'error' ? 6000 : 4200)
      return id
    },
    [dismiss]
  )

  const toast = useMemo(
    () => ({
      success: (message, title) => push('success', message, title),
      error: (message, title) => push('error', message, title),
      warning: (message, title) => push('warning', message, title),
      info: (message, title) => push('info', message, title),
      dismiss,
    }),
    [push, dismiss]
  )

  return (
    <ToastContext.Provider value={toast}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed right-4 bottom-4 z-[60] flex w-full max-w-sm flex-col gap-2.5"
      >
        {toasts.map((item) => {
          const style = TYPE_STYLES[item.type] || TYPE_STYLES.info
          return (
            <div
              key={item.id}
              className={`pointer-events-auto flex items-start gap-3 rounded-xl border p-3.5 shadow-lg ${style.container}`}
            >
              {style.icon}
              <div className="min-w-0 flex-1 text-sm">
                {item.title && <p className="font-semibold text-slate-900">{item.title}</p>}
                <p className="text-xs text-slate-600 leading-relaxed">{item.message}</p>
              </div>
              <button
                type="button"
                onClick={() => dismiss(item.id)}
                aria-label="Dismiss notification"
                className="rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) {
    throw new Error('useToast must be used within a ToastProvider')
  }
  return ctx
}
