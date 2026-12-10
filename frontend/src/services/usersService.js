import { api } from './api'

function cleanParams(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
  )
}

export const usersService = {
  async listUsers(params = {}) {
    const { data } = await api.get('/users', { params: cleanParams(params) })
    return data
  },

  async createUser(payload) {
    const { data } = await api.post('/users', payload)
    return data
  },

  async getUser(id) {
    const { data } = await api.get(`/users/${id}`)
    return data
  },

  async updateUser(id, payload) {
    const { data } = await api.put(`/users/${id}`, payload)
    return data
  },

  async updateStatus(id, isActive) {
    const { data } = await api.patch(`/users/${id}/status`, { is_active: isActive })
    return data
  },

  async assignCentre(id, centreId) {
    const { data } = await api.post(`/users/${id}/assign-centre`, { centre_id: centreId })
    return data
  },

  async resetPassword(id) {
    const { data } = await api.post(`/users/${id}/reset-password`)
    return data
  },
}
