import { Link } from 'react-router-dom'
import { ArrowLeft, Compass } from 'lucide-react'
import { Button } from '../components/ui'
import { getRoleHomePath, useAuth } from '../context/AuthContext'

export function NotFoundPage() {
  const { isAuthenticated, user } = useAuth()
  const target = isAuthenticated ? getRoleHomePath(user?.role) : '/login'

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#F4F7F8] px-4 text-center">
      <div className="max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-[#E6F6F4] text-[#159B91]">
          <Compass className="h-6 w-6" />
        </div>
        <p className="mt-4 text-xs font-bold uppercase tracking-wider text-[#159B91]">404 — Page Not Found</p>
        <h1 className="mt-1 text-xl font-bold text-slate-900">We could not find that view</h1>
        <p className="mt-2 text-sm text-slate-500">
          The page you requested does not exist or you do not have access to this route.
        </p>
        <div className="mt-6">
          <Link to={target}>
            <Button>
              <ArrowLeft className="h-4 w-4" />
              {isAuthenticated ? 'Return to Dashboard' : 'Go to Sign In'}
            </Button>
          </Link>
        </div>
      </div>
    </div>
  )
}
