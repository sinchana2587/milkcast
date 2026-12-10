import { api } from './api'

function cleanParams(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
  )
}

export const forecastsService = {
  async generate(payload) {
    const { data } = await api.post('/forecasts/generate', payload)
    return data
  },

  async list(params = {}) {
    const { data } = await api.get('/forecasts', { params: cleanParams(params) })
    return data
  },

  async getForecast(id) {
    const { data } = await api.get(`/forecasts/${id}`)
    return data
  },

  async getPerformance(params = {}) {
    const { data } = await api.get('/forecasts/performance', { params: cleanParams(params) })
    return data
  },

  async evaluate(payload) {
    const { data } = await api.post('/forecasts/evaluate', payload)
    return data
  },

  async listEvaluations(params = {}) {
    const { data } = await api.get('/forecasts/evaluations', { params: cleanParams(params) })
    return data
  },

  async getHierarchy(params = {}) {
    const { data } = await api.get('/forecasts/hierarchy', { params: cleanParams(params) })
    return data
  },

  async simulateMonsoon(payload) {
    const { data } = await api.post('/forecasts/simulate-monsoon', payload)
    return data
  },
}
