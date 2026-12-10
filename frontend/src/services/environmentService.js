import { api } from './api'

export const environmentService = {
  async getOverview(params = {}) {
    const { data } = await api.get('/environment', { params })
    return data
  },

  async recordWeather(payload) {
    const { data } = await api.post('/environment/weather', payload)
    return data
  },

  async syncWeather(payload = {}) {
    const { data } = await api.post('/environment/weather/sync', payload)
    return data
  },

  async recordObservation(payload) {
    const { data } = await api.post('/environment/observations', payload)
    return data
  },

  async getReferenceContext() {
    const { data } = await api.get('/environment/reference-context')
    return data
  },
}
