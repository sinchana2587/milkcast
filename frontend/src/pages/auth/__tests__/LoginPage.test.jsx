import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../../components/ui'
import { AuthProvider } from '../../../context/AuthContext'
import { authService } from '../../../services/authService'
import { LoginPage } from '../LoginPage'

vi.mock('../../../services/authService', () => ({
  authService: {
    login: vi.fn(),
    refresh: vi.fn(),
    logout: vi.fn(),
    getMe: vi.fn(),
  },
}))

function renderLogin() {
  return render(
    <MemoryRouter initialEntries={['/login']}>
      <ToastProvider>
        <AuthProvider initialState={{ user: null }}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/admin" element={<div>Admin Home</div>} />
            <Route path="/centre" element={<div>Operator Home</div>} />
            <Route path="/change-password" element={<div>Change Password View</div>} />
          </Routes>
        </AuthProvider>
      </ToastProvider>
    </MemoryRouter>
  )
}

describe('LoginPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('shows validation errors when submitting empty credentials', async () => {
    renderLogin()
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))

    expect(await screen.findByText(/email address is required/i)).toBeInTheDocument()
    expect(await screen.findByText(/password is required/i)).toBeInTheDocument()
    expect(authService.login).not.toHaveBeenCalled()
  })

  it('preserves input and shows API error message on failed login', async () => {
    authService.login.mockRejectedValueOnce({
      response: {
        status: 401,
        data: { error: { code: 'INVALID_CREDENTIALS', message: 'Invalid email or password' } },
      },
    })

    renderLogin()
    const emailInput = screen.getByLabelText(/email address/i)
    const passwordInput = screen.getByLabelText(/^password/i)

    fireEvent.change(emailInput, { target: { value: 'admin@dairy.coop' } })
    fireEvent.change(passwordInput, { target: { value: 'wrongpassword' } })
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password')
    expect(emailInput).toHaveValue('admin@dairy.coop')
  })

  it('redirects ADMIN to /admin after successful login', async () => {
    authService.login.mockResolvedValueOnce({
      access_token: 'tok-123',
      token_type: 'bearer',
      expires_in: 900,
      user: {
        id: 1,
        name: 'Admin',
        email: 'admin@dairy.coop',
        role: 'ADMIN',
        must_change_password: false,
        organization: { id: 1, name: 'Coop', code: 'COOP', is_demo: false },
        centre: null,
      },
    })

    renderLogin()
    fireEvent.change(screen.getByLabelText(/email address/i), { target: { value: 'admin@dairy.coop' } })
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'ValidPass123' } })
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))

    await waitFor(() => {
      expect(screen.getByText('Admin Home')).toBeInTheDocument()
    })
  })

  it('redirects user with must_change_password=true to /change-password', async () => {
    authService.login.mockResolvedValueOnce({
      access_token: 'tok-456',
      token_type: 'bearer',
      expires_in: 900,
      user: {
        id: 2,
        name: 'New Operator',
        email: 'op@dairy.coop',
        role: 'OPERATOR',
        must_change_password: true,
        organization: { id: 1, name: 'Coop', code: 'COOP', is_demo: false },
        centre: { id: 3, name: 'Unit 3', centre_code: 'U3', is_active: true },
      },
    })

    renderLogin()
    fireEvent.change(screen.getByLabelText(/email address/i), { target: { value: 'op@dairy.coop' } })
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'TempPass123' } })
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))

    await waitFor(() => {
      expect(screen.getByText('Change Password View')).toBeInTheDocument()
    })
  })
})
