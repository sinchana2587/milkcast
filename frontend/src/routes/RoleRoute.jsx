import { Navigate, Outlet } from 'react-router-dom'
import { getRoleHomePath, useAuth } from '../context/AuthContext'

export function RoleRoute({ allowedRoles = [] }) {
  const { user } = useAuth()

  if (!user) {
    return <Navigate to="/login" replace />
  }

  if (!allowedRoles.includes(user.role)) {
    return <Navigate to={getRoleHomePath(user.role)} replace />
  }

  return <Outlet />
}
