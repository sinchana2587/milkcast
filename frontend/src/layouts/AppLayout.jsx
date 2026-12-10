import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  BarChart3,
  Bell,
  Building2,
  ClipboardList,
  CloudRain,
  Factory,
  FileSpreadsheet,
  History,
  KeyRound,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  PlayCircle,
  PlusCircle,
  Scale,
  Settings,
  ShieldCheck,
  ThermometerSnowflake,
  TrendingUp,
  Truck,
  UserCircle,
  Users,
  X,
} from 'lucide-react'
import { MilkcastLogo } from '../assets/Logo'
import { Badge } from '../components/ui'
import { useAuth } from '../context/AuthContext'

export const ADMIN_NAV_ITEMS = [
  { to: '/admin', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/admin/centres', label: 'Collection Centres', icon: Building2 },
  { to: '/admin/societies', label: 'Village Societies', icon: MapPin },
  { to: '/admin/collections/new', label: 'Milk Collections', icon: PlusCircle },
  { to: '/admin/collections', label: 'Collection History', icon: ClipboardList, end: true },
  { to: '/admin/forecasts', label: 'Forecasting', icon: TrendingUp },
  { to: '/admin/seasonal', label: 'Seasonal Intelligence', icon: CloudRain },
  { to: '/admin/capacity', label: 'Capacity Intelligence', icon: ThermometerSnowflake },
  { to: '/admin/surplus-shortfall', label: 'Surplus & Shortfall', icon: Scale },
  { to: '/admin/tankers', label: 'Transportation', icon: Truck },
  { to: '/admin/processing', label: 'Processing & Inventory', icon: Factory },
  { to: '/admin/alerts', label: 'Alerts & Recommendations', icon: Bell },
  { to: '/admin/reports', label: 'Reports & Analytics', icon: FileSpreadsheet },
  { to: '/admin/users', label: 'User Management', icon: Users },
  { to: '/admin/audit-logs', label: 'Audit Logs', icon: History },
  { to: '/admin/settings', label: 'Settings', icon: Settings },
]

export const MANAGER_NAV_ITEMS = [
  { to: '/manager', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/manager/centres', label: 'Collection Centres', icon: Building2 },
  { to: '/manager/societies', label: 'Village Societies', icon: MapPin },
  { to: '/manager/collections', label: 'Collection History', icon: ClipboardList, end: true },
  { to: '/manager/forecasts', label: 'Forecasting', icon: TrendingUp },
  { to: '/manager/seasonal', label: 'Seasonal Intelligence', icon: CloudRain },
  { to: '/manager/capacity', label: 'Capacity Intelligence', icon: ThermometerSnowflake },
  { to: '/manager/surplus-shortfall', label: 'Surplus & Shortfall', icon: Scale },
  { to: '/manager/tankers', label: 'Transportation', icon: Truck },
  { to: '/manager/processing', label: 'Processing & Inventory', icon: Factory },
  { to: '/manager/alerts', label: 'Alerts & Recommendations', icon: Bell },
  { to: '/manager/reports', label: 'Reports & Analytics', icon: FileSpreadsheet },
]

export const OPERATOR_NAV_ITEMS = [
  { to: '/centre', label: 'My Dashboard', icon: LayoutDashboard, end: true },
  { to: '/centre/collect', label: 'Record Collection', icon: PlusCircle },
  { to: '/centre/history', label: 'Collection History', icon: ClipboardList },
  { to: '/centre/forecast', label: 'My Forecast', icon: BarChart3 },
  { to: '/centre/capacity', label: 'Capacity Status', icon: ThermometerSnowflake },
  { to: '/centre/alerts', label: 'My Alerts', icon: Bell },
  { to: '/centre/profile', label: 'My Profile', icon: UserCircle },
]

function SidebarNav({ items, collapsed, onNavigate }) {
  return (
    <nav aria-label="Main navigation" className="flex-1 space-y-1 overflow-y-auto px-2.5 py-4">
      {items.map((item) => {
        const Icon = item.icon
        return (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            onClick={onNavigate}
            title={collapsed ? item.label : undefined}
            className={({ isActive }) =>
              `group flex items-center gap-3 rounded-lg px-3 py-2.5 text-[13px] font-medium transition-colors ${
                isActive
                  ? 'bg-[#159B91] text-white shadow-xs'
                  : 'text-slate-300 hover:bg-[#1E3A57] hover:text-white'
              } ${collapsed ? 'justify-center px-2' : ''}`
            }
          >
            <Icon className="h-[18px] w-[18px] shrink-0" />
            {!collapsed && <span className="truncate">{item.label}</span>}
          </NavLink>
        )
      })}
    </nav>
  )
}

export function AppLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)

  const isAdmin = user?.role === 'ADMIN'
  const isManager = user?.role === 'PROCUREMENT_MANAGER'
  const isDemo = Boolean(user?.organization?.is_demo)
  const basePath = isAdmin ? '/admin' : isManager ? '/manager' : '/centre'
  const baseItems = isAdmin ? ADMIN_NAV_ITEMS : isManager ? MANAGER_NAV_ITEMS : OPERATOR_NAV_ITEMS
  const navItems =
    (isAdmin || isManager) && isDemo
      ? [...baseItems, { to: `${basePath}/demo-scenario`, label: 'Early Monsoon Demo', icon: PlayCircle }]
      : baseItems

  return (
    <div className="min-h-screen bg-[#F4F7F8] flex">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden lg:flex lg:flex-col lg:shrink-0 bg-[#14283D] text-white transition-all duration-200 ${
          collapsed ? 'w-[72px]' : 'w-64'
        }`}
      >
        <div className={`flex h-16 items-center border-b border-white/10 px-4 ${collapsed ? 'justify-center' : 'justify-between'}`}>
          <MilkcastLogo variant="dark" compact={collapsed} />
        </div>

        <SidebarNav items={navItems} collapsed={collapsed} />

        <div className="border-t border-white/10 p-3">
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-slate-300 hover:bg-[#1E3A57] hover:text-white cursor-pointer ${
              collapsed ? 'justify-center px-2' : ''
            }`}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
            {!collapsed && <span>Collapse sidebar</span>}
          </button>
        </div>
      </aside>

      {/* Mobile Drawer Sidebar */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div
            className="fixed inset-0 bg-slate-900/50"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex w-68 max-w-[85vw] flex-col bg-[#14283D] text-white shadow-xl">
            <div className="flex h-16 items-center justify-between border-b border-white/10 px-4">
              <MilkcastLogo variant="dark" />
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-lg p-1.5 text-slate-300 hover:bg-[#1E3A57] hover:text-white cursor-pointer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <SidebarNav items={navItems} collapsed={false} onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {isDemo && (
          <div
            role="status"
            className="flex flex-wrap items-center justify-center gap-2 bg-amber-500 px-4 py-1.5 text-center text-xs font-semibold tracking-wide text-slate-950"
          >
            <span className="rounded bg-slate-950/15 px-2 py-0.5 uppercase">DEMONSTRATION DATA</span>
            <span>
              You are viewing a sample dairy cooperative environment ({user?.organization?.name}).
            </span>
          </div>
        )}

        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 sm:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden cursor-pointer"
            >
              <Menu className="h-5 w-5" />
            </button>

            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="truncate text-sm font-semibold text-slate-900">
                  {user?.organization?.name || 'Cooperative Workspace'}
                </span>
                {user?.organization?.code && (
                  <span className="hidden sm:inline-block rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">
                    {user.organization.code}
                  </span>
                )}
              </div>
              {!isAdmin && !isManager && user?.centre && (
                <p className="truncate text-xs text-slate-500">
                  Centre: <strong className="font-medium text-slate-700">{user.centre.name}</strong> ({user.centre.centre_code})
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <div className="hidden sm:flex items-center gap-2 border-r border-slate-200 pr-3">
              <div className="text-right leading-tight">
                <p className="text-xs font-semibold text-slate-900">{user?.name}</p>
                <p className="text-[11px] text-slate-500">{user?.email}</p>
              </div>
              <Badge tone={isAdmin ? 'navy' : 'teal'}>
                {isAdmin && <ShieldCheck className="h-3 w-3" />}
                {user?.role}
              </Badge>
            </div>

            <button
              type="button"
              onClick={() => navigate('/change-password')}
              title="Change password"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <KeyRound className="h-3.5 w-3.5 text-slate-500" />
              <span className="hidden md:inline">Password</span>
            </button>

            <button
              type="button"
              onClick={logout}
              title="Sign out"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-red-50 hover:border-red-200 hover:text-[#DC5353] cursor-pointer"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Sign Out</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8">
          <div className="mx-auto max-w-[1400px]">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
