import axios from 'axios'

// Access token kept ONLY in module memory — never localStorage or sessionStorage.
let accessToken = null
let hasActiveSession = false
let refreshPromise = null

let authListeners = {
  onTokenRefreshed: null,
  onAuthFailure: null,
  onPasswordChangeRequired: null,
}

export function registerAuthListeners(listeners) {
  authListeners = { ...authListeners, ...listeners }
}

export function setAccessToken(token) {
  accessToken = token || null
  if (token) {
    hasActiveSession = true
  }
}

export function getAccessToken() {
  return accessToken
}

export function clearAccessToken() {
  accessToken = null
  hasActiveSession = false
}

export function getCookie(name) {
  if (typeof document === 'undefined' || !document.cookie) return ''
  const cookies = document.cookie.split(';')
  for (const raw of cookies) {
    const idx = raw.indexOf('=')
    if (idx === -1) continue
    const key = raw.slice(0, idx).trim()
    if (key === name) {
      return decodeURIComponent(raw.slice(idx + 1).trim())
    }
  }
  return ''
}

export const api = axios.create({
  baseURL: '/api/v1',
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Separate bare client for refresh so interceptor loops cannot happen.
const refreshClient = axios.create({
  baseURL: '/api/v1',
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
})

export async function refreshSession() {
  if (refreshPromise) {
    return refreshPromise
  }

  const csrfToken = getCookie('mc_csrf')
  refreshPromise = refreshClient
    .post('/auth/refresh', null, {
      withCredentials: true,
      headers: csrfToken ? { 'X-CSRF-Token': csrfToken } : {},
    })
    .then((res) => {
      const data = res.data
      if (data?.access_token) {
        setAccessToken(data.access_token)
        authListeners.onTokenRefreshed?.(data)
      }
      return data
    })
    .finally(() => {
      refreshPromise = null
    })

  return refreshPromise
}

api.interceptors.request.use((config) => {
  const token = getAccessToken()
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }

  const method = (config.method || 'get').toLowerCase()
  if (method !== 'get' && method !== 'head') {
    const csrfToken = getCookie('mc_csrf')
    if (csrfToken) {
      config.headers = config.headers || {}
      config.headers['X-CSRF-Token'] = csrfToken
    }
  }

  return config
})

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error?.config
    const status = error?.response?.status
    const errorCode = error?.response?.data?.error?.code

    if (status === 403 && errorCode === 'PASSWORD_CHANGE_REQUIRED') {
      authListeners.onPasswordChangeRequired?.()
      return Promise.reject(error)
    }

    const requestUrl = originalRequest?.url || ''
    const isAuthEndpoint =
      requestUrl.includes('/auth/login') ||
      requestUrl.includes('/auth/refresh') ||
      requestUrl.includes('/auth/forgot-password') ||
      requestUrl.includes('/auth/reset-password')

    const shouldAttemptRefresh =
      status === 401 &&
      !isAuthEndpoint &&
      originalRequest &&
      !originalRequest._retry &&
      (errorCode === 'TOKEN_EXPIRED' || (errorCode === 'INVALID_TOKEN' && hasActiveSession))

    if (shouldAttemptRefresh) {
      originalRequest._retry = true
      try {
        const refreshed = await refreshSession()
        originalRequest.headers = originalRequest.headers || {}
        originalRequest.headers.Authorization = `Bearer ${refreshed.access_token}`
        return api(originalRequest)
      } catch (refreshError) {
        clearAccessToken()
        authListeners.onAuthFailure?.('session_expired')
        return Promise.reject(refreshError)
      }
    }

    if (status === 401 && !isAuthEndpoint && hasActiveSession && errorCode === 'SESSION_REVOKED') {
      clearAccessToken()
      authListeners.onAuthFailure?.('session_expired')
    }

    return Promise.reject(error)
  }
)

export async function downloadCsv(url, params = {}, fallbackFilename = 'export.csv') {
  const response = await api.get(url, {
    params,
    responseType: 'blob',
  })

  const disposition = response.headers?.['content-disposition'] || ''
  let filename = fallbackFilename
  const match = /filename="?([^";]+)"?/i.exec(disposition)
  if (match && match[1]) {
    filename = match[1]
  }

  const blob = new Blob([response.data], { type: 'text/csv;charset=utf-8;' })
  const objectUrl = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.setAttribute('download', filename)
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.URL.revokeObjectURL(objectUrl)
}
