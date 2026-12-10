export function FormAlert({ message, className = '' }) {
  if (!message) return null
  return (
    <div
      role="alert"
      className={`rounded-lg border border-red-200 bg-red-50 p-3 text-xs font-medium text-red-800 ${className}`}
    >
      {message}
    </div>
  )
}
