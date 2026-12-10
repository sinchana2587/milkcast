import { api } from './api'

export const societiesService = {
  async list(params = {}) {
    const { data } = await api.get('/societies', { params })
    return data
  },

  async getSociety(id) {
    const { data } = await api.get(`/societies/${id}`)
    return data
  },

  async createSociety(payload) {
    const { data } = await api.post('/societies', payload)
    return data
  },

  async updateSociety(id, payload) {
    const { data } = await api.put(`/societies/${id}`, payload)
    return data
  },
}
