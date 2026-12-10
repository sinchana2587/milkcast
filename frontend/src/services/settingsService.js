import { api } from './api'

export const settingsService = {
  async getSettings() {
    const { data } = await api.get('/settings')
    return data
  },

  async updateSettings(payload) {
    const { data } = await api.put('/settings', payload)
    return data
  },
}
