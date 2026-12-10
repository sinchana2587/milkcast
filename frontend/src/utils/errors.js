/**
 * Extract structured error details from Axios / API responses.
 * Expected API shape: { error: { code, message, details } }
 */

export function getFieldErrors(details) {
  if (!Array.isArray(details)) return {}
  const map = {}
  for (const item of details) {
    if (item && item.field) {
      map[item.field] = item.message || 'Invalid value'
    }
  }
  return map
}

export function extractApiError(err) {
  if (!err) {
    return {
      code: 'UNKNOWN_ERROR',
      message: 'An unexpected error occurred.',
      status: null,
      details: null,
      fieldErrors: {},
      isNetworkError: false,
    }
  }

  // Network error (backend down, CORS, timeout, offline)
  if (!err.response) {
    return {
      code: 'NETWORK_ERROR',
      message: 'Cannot reach the server. Please check your connection and try again.',
      status: null,
      details: null,
      fieldErrors: {},
      isNetworkError: true,
    }
  }

  const { status, data } = err.response
  const apiErr = data?.error

  if (status === 429 || apiErr?.code === 'RATE_LIMITED') {
    return {
      code: 'RATE_LIMITED',
      message: apiErr?.message || 'Too many requests. Please wait a moment and try again.',
      status,
      details: apiErr?.details ?? null,
      fieldErrors: {},
      isNetworkError: false,
    }
  }

  if (status === 503 || apiErr?.code === 'DATABASE_UNAVAILABLE') {
    return {
      code: 'DATABASE_UNAVAILABLE',
      message: apiErr?.message || 'The database is temporarily unavailable. Please retry shortly.',
      status,
      details: apiErr?.details ?? null,
      fieldErrors: {},
      isNetworkError: false,
    }
  }

  if (apiErr && typeof apiErr === 'object') {
    const details = apiErr.details ?? null
    return {
      code: apiErr.code || 'API_ERROR',
      message: apiErr.message || 'Request failed.',
      status,
      details,
      fieldErrors: getFieldErrors(details),
      isNetworkError: false,
    }
  }

  return {
    code: 'HTTP_ERROR',
    message: typeof data?.detail === 'string' ? data.detail : err.message || 'Request failed.',
    status,
    details: null,
    fieldErrors: {},
    isNetworkError: false,
  }
}

export function applyServerFieldErrors(details, setError) {
  const fieldErrors = getFieldErrors(details)
  if (typeof setError !== 'function') return fieldErrors
  for (const [field, message] of Object.entries(fieldErrors)) {
    setError(field, { type: 'server', message })
  }
  return fieldErrors
}
