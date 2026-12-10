import { api, downloadCsv } from './api'

function cleanParams(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
  )
}

export const reportsService = {
  async listTypes() {
    const { data } = await api.get('/reports')
    return data
  },

  async getReport(type, params = {}) {
    const { data } = await api.get(`/reports/${type}`, { params: cleanParams(params) })
    return data
  },

  async exportCsv(type, params = {}) {
    return downloadCsv(`/reports/${type}/export`, cleanParams(params), `milkcast-${type}.csv`)
  },
}
