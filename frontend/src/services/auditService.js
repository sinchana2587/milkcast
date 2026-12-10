import { api } from './api'

function cleanParams(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
  )
}

export const auditService = {
  async listLogs(params = {}) {
    const { data } = await api.get('/audit-logs', { params: cleanParams(params) })
    return data
  },

  async listActions() {
    const { data } = await api.get('/audit-logs/actions')
    return data
  },
}
