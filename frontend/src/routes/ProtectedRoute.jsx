import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { PageLoader } from '../components/ui'
import { useAuth } from '../context/AuthContext'

export function ProtectedRoute({ allowPasswordChange = false }) {
  const { isAuthenticated, isLoading, user } = useAuth()
  const location = useLocation()

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F4F7F8]">
        <PageLoader label="Restoring secure session..." />
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location }} />
  }

  if (user?.must_change_password && !allowPasswordChange) {
    return <Navigate to="/change-password" replace />
  }

  return <Outlet />
}
