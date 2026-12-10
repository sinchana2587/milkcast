import { api, downloadCsv } from './api'

function cleanParams(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
  )
}

export const collectionsService = {
  async listCollections(params = {}) {
    const { data } = await api.get('/collections', { params: cleanParams(params) })
    return data
  },

  async createCollection(payload) {
    const { data } = await api.post('/collections', payload)
    return data
  },

  async getCollection(id) {
    const { data } = await api.get(`/collections/${id}`)
    return data
  },

  async correctCollection(id, payload) {
    const { data } = await api.put(`/collections/${id}`, payload)
    return data
  },

  async getSummary(params = {}) {
    const { data } = await api.get('/collections/summary', { params: cleanParams(params) })
    return data
  },

  async exportCsv(params = {}) {
    return downloadCsv('/collections/export', cleanParams(params), 'milkcast-collections.csv')
  },

  async importCsv(payload) {
    const { data } = await api.post('/collections/import', payload)
    return data
  },
}
