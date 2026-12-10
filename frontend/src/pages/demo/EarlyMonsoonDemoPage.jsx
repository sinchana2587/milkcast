import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, ArrowRight, Play, Truck } from 'lucide-react'
import {
  CartesianGrid,
  Legend,
  Line,
  ComposedChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  ReferenceLine,
} from 'recharts'
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardDescription,
  CardHeader,
  CardTitle,
  ErrorState,
  FormField,
  Input,
  KpiCard,
  PageHeader,
  PageLoader,
  Select,
  useToast,
} from '../../components/ui'
import { useSettings } from '../../context/SettingsContext'
import { dashboardService } from '../../services/dashboardService'
import { environmentService } from '../../services/environmentService'
import { forecastsService } from '../../services/forecastsService'
import { planningService } from '../../services/planningService'
import { extractApiError } from '../../utils/errors'

export function EarlyMonsoonDemoPage() {
  const { fmtDate, fmtLitres } = useSettings()
  const toast = useToast()

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [overview, setOverview] = useState(null)
  const [env, setEnv] = useState(null)
  const [surplus, setSurplus] = useState(null)
  const [tankers, setTankers] = useState(null)

  const [rainSim, setRainSim] = useState(95)
  const [fodderSim, setFodderSim] = useState('ADEQUATE')
  const [herdSim, setHerdSim] = useState('NORMAL')
  const [simResult, setSimResult] = useState(null)
  const [simulating, setSimulating] = useState(false)

  const loadScenario = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [ov, en, sur, tnk, sim] = await Promise.all([
        dashboardService.getOverview(),
        environmentService.getOverview({ days: 30 }),
        planningService.getSurplusShortfall(),
        planningService.getTankerRequirements(),
        forecastsService.simulateMonsoon({
          horizon_days: 14,
          simulated_7d_rainfall_mm: 95,
          simulated_fodder_status: 'ADEQUATE',
          simulated_herd_health: 'NORMAL',
        }),
      ])
      setOverview(ov)
      setEnv(en)
      setSurplus(sur)
      setTankers(tnk)
      setSimResult(sim)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadScenario()
  }, [loadScenario])

  const runSimulation = async () => {
    setSimulating(true)
    try {
      const sim = await forecastsService.simulateMonsoon({
        horizon_days: 14,
        simulated_7d_rainfall_mm: Number(rainSim),
        simulated_fodder_status: fodderSim,
        simulated_herd_health: herdSim,
      })
      setSimResult(sim)
      toast.success('Monsoon scenario simulation updated.')
    } catch (err) {
      toast.error(extractApiError(err).message)
    } finally {
      setSimulating(false)
    }
  }

  if (loading) return <PageLoader label="Loading Early Monsoon Surge Scenario..." />
  if (error) return <ErrorState error={error} onRetry={loadScenario} />

  const summary = env?.summary || {}
  const kpis = overview?.kpis || {}

  const steps = [
    {
      step: '1. The Problem',
      text: 'Procurement fluctuates sharply at seasonal transitions — especially early monsoon onset when green fodder availability rebounds.',
    },
    {
      step: '2. Historical Situation',
      text: `Current 30-day average is ${fmtLitres(kpis.month_avg_collection_l)}/day; trailing 7-day average has shifted to ${fmtLitres(kpis.week_avg_collection_l)}/day.`,
    },
    {
      step: '3. Seasonal Change',
      text: `Observed 7-day rainfall is ${summary.observed_rainfall_7d_mm ?? 0} mm (${summary.monsoon_status}); procurement momentum is ${summary.procurement_momentum_pct ?? 0}%.`,
    },
    {
      step: '4. Seasonal Forecast',
      text: `Tomorrow's multi-factor forecast stands at ${fmtLitres(kpis.tomorrow_predicted_l)} across ${kpis.active_centres} centres.`,
    },
    {
      step: '5. Capacity Risk',
      text: `Available chilling is ${fmtLitres(kpis.total_available_capacity_l)}; chilling overflow reaches ${fmtLitres(surplus?.chilling_overflow_l)}.`,
    },
    {
      step: '6. Operational Consequence',
      text: `Estimated ${tankers?.estimated_total_additional_loads ?? 0} additional tanker load(s) needed while powder inventory sits at ${surplus?.milk_powder_inventory_tonnes ?? 0} t.`,
    },
    {
      step: '7. Proactive Decision',
      text: 'Pre-book evacuation tankers and shift surplus toward liquid sales before chilling tanks saturate or powder stocks compound losses.',
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        title="Early Monsoon Surge Demonstration"
        subtitle="End-to-end Problem 7 scenario showing how MILKCAST anticipates seasonal surges before capacity fails."
      />

      <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-950 flex items-center justify-between gap-4 flex-wrap">
        <div>
          <Badge tone="amber" className="mr-2">DEMONSTRATION SCENARIO</Badge>
          <strong>MILKCAST moves dairy unions from reactive procurement firefighting to proactive operational planning.</strong>
        </div>
        <span className="text-[11px] text-amber-800">Simulated / Demo Scenario — not live KMF or MyMUL operational records.</span>
      </div>

      {/* 7-Step Flow */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
        {steps.map((s) => (
          <Card key={s.step}>
            <CardBody className="space-y-1">
              <p className="text-xs font-bold text-[#143A2F] flex items-center gap-1">
                <ArrowRight className="h-3.5 w-3.5 text-[#159B91]" />
                {s.step}
              </p>
              <p className="text-xs text-slate-600 leading-relaxed">{s.text}</p>
            </CardBody>
          </Card>
        ))}
      </div>

      {/* Interactive Simulator */}
      <Card>
        <CardHeader>
          <CardTitle>Interactive 14-Day Monsoon Surge Simulator</CardTitle>
          <CardDescription>
            Adjust simulated rainfall, fodder and herd conditions to compare baseline vs seasonal multi-factor forecast against installed chilling limits
          </CardDescription>
        </CardHeader>
        <CardBody className="space-y-5">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4 items-end">
            <FormField label="Simulated 7-Day Rainfall (mm)" htmlFor="sim-rain">
              <Input
                id="sim-rain"
                type="number"
                min="0"
                max="500"
                value={rainSim}
                onChange={(e) => setRainSim(e.target.value)}
              />
            </FormField>
            <FormField label="Fodder Availability" htmlFor="sim-fodder">
              <Select id="sim-fodder" value={fodderSim} onChange={(e) => setFodderSim(e.target.value)}>
                <option value="ADEQUATE">Adequate (Monsoon Flush)</option>
                <option value="MODERATE">Moderate</option>
                <option value="SHORTAGE">Shortage</option>
                <option value="CRITICAL">Critical</option>
              </Select>
            </FormField>
            <FormField label="Herd Health" htmlFor="sim-herd">
              <Select id="sim-herd" value={herdSim} onChange={(e) => setHerdSim(e.target.value)}>
                <option value="NORMAL">Normal</option>
                <option value="HEAT_STRESS">Heat Stress</option>
                <option value="DISEASE_OUTBREAK">Disease Outbreak</option>
              </Select>
            </FormField>
            <Button onClick={runSimulation} loading={simulating}>
              <Play className="h-4 w-4" />
              Run Simulation
            </Button>
          </div>

          {simResult?.peak_day && (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <KpiCard
                label="Peak Simulated Arrival"
                value={fmtLitres(simResult.peak_day.simulated_l)}
                subtitle={`On ${fmtDate(simResult.peak_day.date)} (vs ${fmtLitres(simResult.peak_day.baseline_l)} baseline)`}
                tone="teal"
              />
              <KpiCard
                label="Monsoon Uplift Delta"
                value={`+${fmtLitres(simResult.peak_day.delta_l)}`}
                subtitle="Simulated seasonal adjustment"
                icon={AlertTriangle}
                tone={simResult.peak_day.delta_l > 0 ? 'amber' : 'green'}
              />
              <KpiCard
                label="Peak Overflow Above Installed"
                value={fmtLitres(simResult.peak_day.projected_over_installed_l)}
                subtitle={`Installed limit: ${fmtLitres(simResult.peak_day.installed_chilling_l)}`}
                icon={Truck}
                tone={simResult.peak_day.projected_over_installed_l > 0 ? 'red' : 'green'}
              />
            </div>
          )}

          {simResult?.series?.length > 0 && (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={simResult.series.map((s) => ({ ...s, label: fmtDate(s.date) }))}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                  <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                  <Tooltip formatter={(v, n) => [fmtLitres(v), n]} />
                  <Legend wrapperStyle={{ fontSize: '12px' }} />
                  <ReferenceLine
                    y={simResult.peak_day?.installed_chilling_l}
                    stroke="#DC5353"
                    strokeDasharray="4 4"
                    label={{ value: 'Installed Chilling Cap.', position: 'insideTopRight', fill: '#DC5353', fontSize: 11 }}
                  />
                  <Line type="monotone" dataKey="baseline_l" name="Baseline Forecast (L)" stroke="#64748B" strokeDasharray="4 4" strokeWidth={2} />
                  <Line type="monotone" dataKey="simulated_l" name="Simulated Seasonal Forecast (L)" stroke="#143A2F" strokeWidth={2.5} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  )
}
