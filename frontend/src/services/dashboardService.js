import { api } from './api'

function cleanParams(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
  )
}

export const dashboardService = {
  async getOverview() {
    const { data } = await api.get('/dashboard/overview')
    return data
  },

  async getCentreComparison(params = {}) {
    const { data } = await api.get('/dashboard/centre-comparison', { params: cleanParams(params) })
    return data
  },

  async getForecastPerformance(params = {}) {
    const { data } = await api.get('/dashboard/forecast-performance', { params: cleanParams(params) })
    return data
  },

  async getCollectionTrends(params = {}) {
    const { data } = await api.get('/dashboard/collection-trends', { params: cleanParams(params) })
    return data
  },

  async getCapacityRisk(params = {}) {
    const { data } = await api.get('/dashboard/capacity-risk', { params: cleanParams(params) })
    return data
  },

  async getForecastOutlook(params = {}) {
    const { data } = await api.get('/dashboard/forecast-outlook', { params: cleanParams(params) })
    return data
  },

  async getSocietyContributions(params = {}) {
    const { data } = await api.get('/dashboard/society-contributions', { params: cleanParams(params) })
    return data
  },
}
