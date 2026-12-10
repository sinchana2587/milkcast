import { api } from './api'

function cleanParams(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
  )
}

export const alertsService = {
  async list(params = {}) {
    const { data } = await api.get('/alerts', { params: cleanParams(params) })
    return data
  },

  async getSummary() {
    const { data } = await api.get('/alerts/summary')
    return data
  },

  async getAlert(id) {
    const { data } = await api.get(`/alerts/${id}`)
    return data
  },

  async updateStatus(id, payload) {
    const { data } = await api.patch(`/alerts/${id}`, payload)
    return data
  },

  async evaluate(payload = {}) {
    const { data } = await api.post('/alerts/evaluate', payload)
    return data
  },
}
