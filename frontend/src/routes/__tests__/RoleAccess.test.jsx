import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui'
import { AuthProvider } from '../../context/AuthContext'
import { SettingsProvider } from '../../context/SettingsContext'
import { AppRoutes } from '../AppRoutes'

vi.mock('../../services/settingsService', () => ({
  settingsService: {
    getSettings: vi.fn().mockResolvedValue({
      date_format: 'DD MMM YYYY',
      volume_unit: 'L',
      timezone: 'UTC',
    }),
  },
}))

vi.mock('../../services/dashboardService', () => ({
  dashboardService: {
    getOverview: vi.fn().mockResolvedValue({
      today: '2026-12-09',
      tomorrow: '2026-12-10',
      generated_at: '2026-12-09T10:00:00Z',
      kpis: {},
      highest_risk: [],
      recent_alerts: [],
      recent_collections: [],
      missing_entries: [],
      open_alerts: 0,
    }),
    getCollectionTrends: vi.fn().mockResolvedValue({ series: [], rolling_7_day: [] }),
    getForecastOutlook: vi.fn().mockResolvedValue({ series: [] }),
    getForecastPerformance: vi.fn().mockResolvedValue({ series: [], metrics: {} }),
    getCentreComparison: vi.fn().mockResolvedValue({ items: [] }),
    getSocietyContributions: vi.fn().mockResolvedValue({ items: [] }),
  },
}))

function renderWithAuth(user, initialRoute) {
  return render(
    <MemoryRouter initialEntries={[initialRoute]}>
      <ToastProvider>
        <AuthProvider initialState={{ user }}>
          <SettingsProvider>
            <AppRoutes />
          </SettingsProvider>
        </AuthProvider>
      </ToastProvider>
    </MemoryRouter>
  )
}

const operatorUser = {
  id: 2,
  name: 'Kiran Operator',
  email: 'op@dairy.coop',
  role: 'OPERATOR',
  must_change_password: false,
  organization: { id: 1, name: 'Anand Dairy Coop', code: 'ADC', is_demo: false },
  centre: { id: 10, name: 'North Unit', centre_code: 'NU-01', is_active: true },
}

const adminUser = {
  id: 1,
  name: 'Asha Admin',
  email: 'admin@dairy.coop',
  role: 'ADMIN',
  must_change_password: false,
  organization: { id: 1, name: 'Demo Dairy Coop', code: 'DEMO', is_demo: true },
  centre: null,
}

describe('Role-based route protection and sidebar separation', () => {
  it('redirects unauthenticated users from /admin to /login', async () => {
    renderWithAuth(null, '/admin')
    expect(await screen.findByRole('heading', { name: /sign in to milkcast/i })).toBeInTheDocument()
  })

  it('redirects OPERATOR away from /admin/users to /centre and hides admin nav items', async () => {
    renderWithAuth(operatorUser, '/admin/users')

    expect(await screen.findByText(/North Unit \(NU-01\)/i)).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: /main navigation/i })
    expect(within(nav).getByRole('link', { name: /my dashboard/i })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: /record collection/i })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: /my forecast/i })).toBeInTheDocument()

    // Admin-only links must never appear for operators
    expect(within(nav).queryByRole('link', { name: /user management/i })).not.toBeInTheDocument()
    expect(within(nav).queryByRole('link', { name: /audit logs/i })).not.toBeInTheDocument()
    expect(within(nav).queryByRole('link', { name: /reports & analytics/i })).not.toBeInTheDocument()
    expect(within(nav).queryByRole('link', { name: /settings/i })).not.toBeInTheDocument()
  })

  it('shows admin navigation and DEMONSTRATION DATA banner for demo org admins', async () => {
    renderWithAuth(adminUser, '/admin')

    expect(await screen.findByText(/demonstration data/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /collection centres/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /user management/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /audit logs/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /settings/i })).toBeInTheDocument()
  })

  it('forces users with must_change_password=true to /change-password', async () => {
    renderWithAuth({ ...operatorUser, must_change_password: true }, '/centre')
    expect(await screen.findByRole('heading', { name: /change password/i })).toBeInTheDocument()
    expect(screen.getByText(/must change your temporary password/i)).toBeInTheDocument()
  })

  it('allows PROCUREMENT_MANAGER on /manager while hiding admin-only links', async () => {
    const managerUser = {
      id: 3,
      name: 'Priya Manager',
      email: 'mgr@dairy.coop',
      role: 'PROCUREMENT_MANAGER',
      must_change_password: false,
      organization: { id: 1, name: 'Anand Dairy Coop', code: 'ADC', is_demo: false },
      centre: null,
    }
    renderWithAuth(managerUser, '/manager')

    expect(await screen.findByText(/anand dairy coop/i)).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: /main navigation/i })
    expect(within(nav).getByRole('link', { name: /surplus & shortfall/i })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: /transportation/i })).toBeInTheDocument()
    expect(within(nav).queryByRole('link', { name: /user management/i })).not.toBeInTheDocument()
    expect(within(nav).queryByRole('link', { name: /settings/i })).not.toBeInTheDocument()
  })

  it('renders 404 page for unknown routes', async () => {
    renderWithAuth(operatorUser, '/non-existent-route')
    expect(await screen.findByText(/404 — page not found/i)).toBeInTheDocument()
  })
})
