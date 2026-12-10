import { MilkcastLogo } from '../assets/Logo'

export function AuthLayout({ children, subtitle = 'Dairy Procurement & Chilling Capacity Intelligence' }) {
  return (
    <div className="min-h-screen bg-[#F4F7F8] flex flex-col lg:flex-row">
      {/* Left branding panel on large screens */}
      <div className="hidden lg:flex lg:w-[44%] xl:w-[40%] flex-col justify-between bg-[#14283D] p-10 text-white">
        <div>
          <MilkcastLogo variant="dark" />
          <p className="mt-8 text-2xl font-bold leading-snug tracking-tight text-white">
            Predict milk arrivals before chilling tanks run out of headroom.
          </p>
          <p className="mt-3 text-sm leading-relaxed text-slate-300">
            {subtitle} for multi-centre dairy cooperatives — connecting shift procurement entries,
            short-horizon arrival forecasting, and real-time chilling tank capacity risk alerts.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 border-t border-white/10 pt-6 text-xs text-slate-300">
          <div className="flex items-start gap-3">
            <span className="mt-0.5 h-2 w-2 rounded-full bg-[#159B91] shrink-0" />
            <div>
              <p className="font-semibold text-white">Shift-level arrival tracking</p>
              <p className="mt-0.5 text-slate-400">Morning & evening collections with audit-trailed corrections</p>
            </div>
          </div>
          <div className="flex items-start gap-3">
            <span className="mt-0.5 h-2 w-2 rounded-full bg-[#159B91] shrink-0" />
            <div>
              <p className="font-semibold text-white">Capacity overflow prevention</p>
              <p className="mt-0.5 text-slate-400">Live chilling availability matched against 7-day volume forecasts</p>
            </div>
          </div>
        </div>
      </div>

      {/* Right form panel */}
      <div className="flex flex-1 flex-col items-center justify-center px-4 py-10 sm:px-8">
        <div className="mb-8 lg:hidden">
          <MilkcastLogo variant="light" />
        </div>
        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-7 shadow-sm sm:p-8">
          {children}
        </div>
        <p className="mt-6 text-center text-xs text-slate-500">
          MILKCAST Enterprise Cooperative Operations
        </p>
      </div>
    </div>
  )
}
