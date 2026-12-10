import { api } from './api'

function cleanParams(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
  )
}

export const centresService = {
  async listCentres(params = {}) {
    const { data } = await api.get('/centres', { params: cleanParams(params) })
    return data
  },

  async createCentre(payload) {
    const { data } = await api.post('/centres', payload)
    return data
  },

  async getCentre(id) {
    const { data } = await api.get(`/centres/${id}`)
    return data
  },

  async updateCentre(id, payload) {
    const { data } = await api.put(`/centres/${id}`, payload)
    return data
  },

  async updateCentreStatus(id, isActive) {
    const { data } = await api.patch(`/centres/${id}/status`, { is_active: isActive })
    return data
  },

  async getCentreCollections(id, params = {}) {
    const { data } = await api.get(`/centres/${id}/collections`, { params: cleanParams(params) })
    return data
  },

  async getCentreForecast(id, params = {}) {
    const { data } = await api.get(`/centres/${id}/forecast`, { params: cleanParams(params) })
    return data
  },

  async getCentreCapacity(id, params = {}) {
    const { data } = await api.get(`/centres/${id}/capacity`, { params: cleanParams(params) })
    return data
  },
}
