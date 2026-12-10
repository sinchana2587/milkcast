import { api } from './api'

function cleanParams(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
  )
}

export const capacityService = {
  async getOverview(params = {}) {
    const { data } = await api.get('/capacity/overview', { params: cleanParams(params) })
    return data
  },

  async getCentresCapacity(params = {}) {
    const { data } = await api.get('/capacity/centres', { params: cleanParams(params) })
    return data
  },

  async createSnapshot(payload) {
    const { data } = await api.post('/capacity/snapshot', payload)
    return data
  },

  async getHistory(centreId, params = {}) {
    const { data } = await api.get(`/capacity/history/${centreId}`, { params: cleanParams(params) })
    return data
  },
}
