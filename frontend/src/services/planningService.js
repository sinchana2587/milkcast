import { api } from './api'

export const planningService = {
  async getSurplusShortfall(params = {}) {
    const { data } = await api.get('/planning/surplus', { params })
    return data
  },

  async listCommitments() {
    const { data } = await api.get('/planning/commitments')
    return data
  },

  async createCommitment(payload) {
    const { data } = await api.post('/planning/commitments', payload)
    return data
  },

  async listTankers() {
    const { data } = await api.get('/transport/tankers')
    return data
  },

  async createTanker(payload) {
    const { data } = await api.post('/transport/tankers', payload)
    return data
  },

  async getTankerRequirements(params = {}) {
    const { data } = await api.get('/transport/requirements', { params })
    return data
  },

  async createAssignment(payload) {
    const { data } = await api.post('/transport/assignments', payload)
    return data
  },

  async updateAssignmentStatus(id, status) {
    const { data } = await api.patch(`/transport/assignments/${id}`, { status })
    return data
  },

  async listPlants() {
    const { data } = await api.get('/processing/plants')
    return data
  },

  async createPlant(payload) {
    const { data } = await api.post('/processing/plants', payload)
    return data
  },

  async updatePlant(id, payload) {
    const { data } = await api.put(`/processing/plants/${id}`, payload)
    return data
  },

  async getProcessingOverview(params = {}) {
    const { data } = await api.get('/processing/overview', { params })
    return data
  },

  async recordInventory(payload) {
    const { data } = await api.post('/inventory', payload)
    return data
  },
}
