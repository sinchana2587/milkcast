import { Navigate, Route, Routes } from 'react-router-dom'
import { PageLoader } from '../components/ui'
import { getRoleHomePath, useAuth } from '../context/AuthContext'
import { AppLayout } from '../layouts/AppLayout'
import { AlertsPage } from '../pages/alerts/AlertsPage'
import { AuditLogsPage } from '../pages/audit/AuditLogsPage'
import { ChangePasswordPage } from '../pages/auth/ChangePasswordPage'
import { ForgotPasswordPage } from '../pages/auth/ForgotPasswordPage'
import { LoginPage } from '../pages/auth/LoginPage'
import { ResetPasswordPage } from '../pages/auth/ResetPasswordPage'
import { CapacityIntelligencePage } from '../pages/capacity/CapacityIntelligencePage'
import { CentreDetailPage } from '../pages/centres/CentreDetailPage'
import { CentresListPage } from '../pages/centres/CentresListPage'
import { CollectionEntryPage } from '../pages/collections/CollectionEntryPage'
import { CollectionHistoryPage } from '../pages/collections/CollectionHistoryPage'
import { AdminDashboard } from '../pages/dashboard/AdminDashboard'
import { OperatorDashboard } from '../pages/dashboard/OperatorDashboard'
import { EarlyMonsoonDemoPage } from '../pages/demo/EarlyMonsoonDemoPage'
import { SeasonalIntelligencePage } from '../pages/environment/SeasonalIntelligencePage'
import { ForecastingPage } from '../pages/forecasts/ForecastingPage'
import { OperatorForecastPage } from '../pages/forecasts/OperatorForecastPage'
import { NotFoundPage } from '../pages/NotFoundPage'
import { ProcessingInventoryPage } from '../pages/planning/ProcessingInventoryPage'
import { SurplusShortfallPage } from '../pages/planning/SurplusShortfallPage'
import { TankerPlanningPage } from '../pages/planning/TankerPlanningPage'
import { ProfilePage } from '../pages/profile/ProfilePage'
import { ReportsPage } from '../pages/reports/ReportsPage'
import { SettingsPage } from '../pages/settings/SettingsPage'
import { SocietiesPage } from '../pages/societies/SocietiesPage'
import { UsersPage } from '../pages/users/UsersPage'
import { ProtectedRoute } from './ProtectedRoute'
import { RoleRoute } from './RoleRoute'

function RootRedirect() {
  const { isAuthenticated, isLoading, user } = useAuth()
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F4F7F8]">
        <PageLoader label="Loading MILKCAST..." />
      </div>
    )
  }
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />
  }
  if (user?.must_change_password) {
    return <Navigate to="/change-password" replace />
  }
  return <Navigate to={getRoleHomePath(user?.role)} replace />
}

function PublicOnlyRoute({ children }) {
  const { isAuthenticated, isLoading, user } = useAuth()
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F4F7F8]">
        <PageLoader label="Checking session..." />
      </div>
    )
  }
  if (isAuthenticated) {
    if (user?.must_change_password) {
      return <Navigate to="/change-password" replace />
    }
    return <Navigate to={getRoleHomePath(user?.role)} replace />
  }
  return children
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<RootRedirect />} />

      {/* Public Auth Routes */}
      <Route
        path="/login"
        element={
          <PublicOnlyRoute>
            <LoginPage />
          </PublicOnlyRoute>
        }
      />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />

      {/* Authenticated Password Change (allowed even when must_change_password is true) */}
      <Route element={<ProtectedRoute allowPasswordChange />}>
        <Route path="/change-password" element={<ChangePasswordPage />} />
      </Route>

      {/* Admin Routes */}
      <Route element={<ProtectedRoute />}>
        <Route element={<RoleRoute allowedRoles={['ADMIN']} />}>
          <Route element={<AppLayout />}>
            <Route path="/admin" element={<AdminDashboard />} />
            <Route path="/admin/centres" element={<CentresListPage />} />
            <Route path="/admin/centres/:id" element={<CentreDetailPage />} />
            <Route path="/admin/societies" element={<SocietiesPage />} />
            <Route path="/admin/collections/new" element={<CollectionEntryPage />} />
            <Route path="/admin/collections" element={<CollectionHistoryPage />} />
            <Route path="/admin/forecasts" element={<ForecastingPage />} />
            <Route path="/admin/seasonal" element={<SeasonalIntelligencePage />} />
            <Route path="/admin/capacity" element={<CapacityIntelligencePage />} />
            <Route path="/admin/surplus-shortfall" element={<SurplusShortfallPage />} />
            <Route path="/admin/tankers" element={<TankerPlanningPage />} />
            <Route path="/admin/processing" element={<ProcessingInventoryPage />} />
            <Route path="/admin/demo-scenario" element={<EarlyMonsoonDemoPage />} />
            <Route path="/admin/alerts" element={<AlertsPage />} />
            <Route path="/admin/reports" element={<ReportsPage />} />
            <Route path="/admin/users" element={<UsersPage />} />
            <Route path="/admin/audit-logs" element={<AuditLogsPage />} />
            <Route path="/admin/settings" element={<SettingsPage />} />
          </Route>
        </Route>

        {/* Procurement Manager Routes */}
        <Route element={<RoleRoute allowedRoles={['PROCUREMENT_MANAGER']} />}>
          <Route element={<AppLayout />}>
            <Route path="/manager" element={<AdminDashboard />} />
            <Route path="/manager/centres" element={<CentresListPage />} />
            <Route path="/manager/centres/:id" element={<CentreDetailPage />} />
            <Route path="/manager/societies" element={<SocietiesPage />} />
            <Route path="/manager/collections" element={<CollectionHistoryPage />} />
            <Route path="/manager/forecasts" element={<ForecastingPage />} />
            <Route path="/manager/seasonal" element={<SeasonalIntelligencePage />} />
            <Route path="/manager/capacity" element={<CapacityIntelligencePage />} />
            <Route path="/manager/surplus-shortfall" element={<SurplusShortfallPage />} />
            <Route path="/manager/tankers" element={<TankerPlanningPage />} />
            <Route path="/manager/processing" element={<ProcessingInventoryPage />} />
            <Route path="/manager/demo-scenario" element={<EarlyMonsoonDemoPage />} />
            <Route path="/manager/alerts" element={<AlertsPage />} />
            <Route path="/manager/reports" element={<ReportsPage />} />
          </Route>
        </Route>

        {/* Operator Routes */}
        <Route element={<RoleRoute allowedRoles={['OPERATOR']} />}>
          <Route element={<AppLayout />}>
            <Route path="/centre" element={<OperatorDashboard />} />
            <Route path="/centre/collect" element={<CollectionEntryPage />} />
            <Route path="/centre/history" element={<CollectionHistoryPage />} />
            <Route path="/centre/forecast" element={<OperatorForecastPage />} />
            <Route path="/centre/capacity" element={<CapacityIntelligencePage />} />
            <Route path="/centre/alerts" element={<AlertsPage />} />
            <Route path="/centre/profile" element={<ProfilePage />} />
          </Route>
        </Route>
      </Route>

      <Route path="/404" element={<NotFoundPage />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}
