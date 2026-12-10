import { api, clearAccessToken, getCookie, refreshSession, setAccessToken } from './api'

export const authService = {
  async login(payload) {
    const { data } = await api.post('/auth/login', payload)
    if (data?.access_token) {
      setAccessToken(data.access_token)
    }
    return data
  },

  async refresh() {
    return refreshSession()
  },

  async logout() {
    const csrfToken = getCookie('mc_csrf')
    try {
      await api.post('/auth/logout', null, {
        headers: csrfToken ? { 'X-CSRF-Token': csrfToken } : {},
      })
    } finally {
      clearAccessToken()
    }
  },

  async getMe() {
    const { data } = await api.get('/auth/me')
    return data
  },

  async updateMe(payload) {
    const { data } = await api.put('/auth/me', payload)
    return data
  },

  async changePassword(payload) {
    const { data } = await api.post('/auth/change-password', payload)
    if (data?.access_token) {
      setAccessToken(data.access_token)
    }
    return data
  },

  async forgotPassword(payload) {
    const { data } = await api.post('/auth/forgot-password', payload)
    return data
  },

  async resetPassword(payload) {
    const { data } = await api.post('/auth/reset-password', payload)
    return data
  },
}
