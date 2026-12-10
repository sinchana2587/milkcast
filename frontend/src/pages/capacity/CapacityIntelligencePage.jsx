import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { PlusCircle, ThermometerSnowflake } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  Input,
  KpiCard,
  PageHeader,
  RiskBadge,
  Table,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { useCentresList } from '../../hooks/useCentresList'
import { capacityService } from '../../services/capacityService'
import { extractApiError } from '../../utils/errors'
import { addDaysIso, formatPercent, getTodayIso } from '../../utils/formatters'
import { CapacityHistoryDrawer } from './CapacityHistoryDrawer'
import { SnapshotModal } from './SnapshotModal'

export function CapacityIntelligencePage() {
  const { user } = useAuth()
  const { settings, fmtDate, fmtLitres } = useSettings()
  const isAdmin = user?.role === 'ADMIN' || user?.role === 'PROCUREMENT_MANAGER'
  const basePath = user?.role === 'ADMIN' ? '/admin' : user?.role === 'PROCUREMENT_MANAGER' ? '/manager' : '/centre'
  const centres = useCentresList({ activeOnly: true, enabled: isAdmin })

  const defaultTargetDate = addDaysIso(settings?.today || getTodayIso(), 1)
  const [targetDate, setTargetDate] = useState(defaultTargetDate)
  const [overview, setOverview] = useState(null)
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const [snapshotModalOpen, setSnapshotModalOpen] = useState(false)
  const [snapshotCentreId, setSnapshotCentreId] = useState(null)
  const [historyCentre, setHistoryCentre] = useState(null)

  useEffect(() => {
    if (settings?.today) {
      setTargetDate(addDaysIso(settings.today, 1))
    }
  }, [settings?.today])

  const loadCapacity = useCallback(async () => {
    if (!isAdmin && !user?.centre?.id) {
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    try {
      const promises = [capacityService.getCentresCapacity({ target_date: targetDate || undefined })]
      if (isAdmin) {
        promises.push(capacityService.getOverview({ target_date: targetDate || undefined }))
      }
      const [listRes, ovRes] = await Promise.all(promises)
      setItems(listRes?.items || [])
      if (ovRes) setOverview(ovRes)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [isAdmin, user?.centre?.id, targetDate])

  useEffect(() => {
    loadCapacity()
  }, [loadCapacity])

  if (!isAdmin && !user?.centre?.id) {
    return (
      <div className="space-y-6">
        <PageHeader title="Capacity Status" />
        <EmptyState
          title="No collection centre assigned"
          description="You must be assigned to a collection centre to view or record chilling capacity."
        />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={isAdmin ? 'Chilling Capacity Intelligence' : 'Centre Capacity Status'}
        subtitle="Match live chilling tank availability against predicted milk arrivals."
        breadcrumbs={[
          { label: isAdmin ? 'Dashboard' : 'My Dashboard', to: basePath },
          { label: isAdmin ? 'Capacity Intelligence' : 'Capacity Status' },
        ]}
        actions={
          <>
            <Input
              type="date"
              aria-label="Target forecast date"
              value={targetDate}
              onChange={(e) => setTargetDate(e.target.value)}
              className="w-44"
            />
            <Button
              size="sm"
              onClick={() => {
                setSnapshotCentreId(isAdmin ? null : user?.centre?.id)
                setSnapshotModalOpen(true)
              }}
            >
              <PlusCircle className="h-4 w-4" />
              Record Snapshot
            </Button>
          </>
        }
      />

      {isAdmin && overview && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
            <KpiCard
              label="Total Installed"
              value={fmtLitres(overview.total_installed_l)}
              subtitle={`${overview.centres_total} total centres`}
              icon={ThermometerSnowflake}
            />
            <KpiCard
              label="Valid Available Capacity"
              value={fmtLitres(overview.total_available_l)}
              subtitle={`${overview.centres_with_capacity_data} fresh · ${overview.centres_missing_capacity} missing`}
              tone={overview.centres_missing_capacity > 0 ? 'amber' : 'teal'}
            />
            <KpiCard
              label="Occupied / Unavail."
              value={fmtLitres(overview.total_occupied_l)}
              subtitle={`Maintenance: ${fmtLitres(overview.total_unavailable_l)}`}
            />
            <KpiCard
              label="Predicted Arrivals"
              value={fmtLitres(overview.total_predicted_l)}
              subtitle={`Target ${fmtDate(overview.target_date)} (${overview.centres_with_forecast} centres)`}
            />
            <KpiCard
              label="Over / High Risk"
              value={`${(overview.risk_counts?.OVER_CAPACITY ?? 0) + (overview.risk_counts?.HIGH_RISK ?? 0)}`}
              subtitle={`Warning: ${overview.risk_counts?.WARNING ?? 0} · Unknown: ${overview.risk_counts?.UNKNOWN ?? 0}`}
              tone={
                (overview.risk_counts?.OVER_CAPACITY ?? 0) + (overview.risk_counts?.HIGH_RISK ?? 0) > 0
                  ? 'red'
                  : 'green'
              }
            />
          </div>

          {overview.thresholds && (
            <div className="flex flex-wrap items-center gap-4 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600">
              <span className="font-semibold text-slate-800">Active Thresholds:</span>
              <span>Basis: <strong>{overview.thresholds.capacity_basis}</strong></span>
              <span>Warning: <strong>{overview.thresholds.warning_threshold_pct}%</strong></span>
              <span>High Risk: <strong>{overview.thresholds.high_risk_threshold_pct}%</strong></span>
              <span>Over Capacity: <strong>{overview.thresholds.over_capacity_threshold_pct}%</strong></span>
              <span>Max Snapshot Age: <strong>{overview.thresholds.capacity_snapshot_max_age_hours}h</strong></span>
            </div>
          )}
        </>
      )}

      {error ? (
        <ErrorState error={error} onRetry={loadCapacity} />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Centre Capacity & Risk Matrix</CardTitle>
            <CardDescription>
              Target date {fmtDate(targetDate)} — click any centre row to view snapshot history and trend
            </CardDescription>
          </CardHeader>
          <Table
            loading={loading}
            rows={items}
            rowKey={(r) => r.centre_id}
            onRowClick={(r) => setHistoryCentre(r)}
            emptyMessage="No centre capacity data available."
            columns={[
              {
                key: 'centre_name',
                label: 'Centre',
                render: (r) => (
                  <div>
                    {isAdmin ? (
                      <Link
                        to={`${basePath}/centres/${r.centre_id}`}
                        onClick={(e) => e.stopPropagation()}
                        className="font-semibold text-slate-900 hover:text-[#159B91]"
                      >
                        {r.centre_name}
                      </Link>
                    ) : (
                      <span className="font-semibold text-slate-900">{r.centre_name}</span>
                    )}
                    <p className="font-mono text-[11px] text-slate-500">{r.centre_code}</p>
                  </div>
                ),
              },
              {
                key: 'snapshot_status',
                label: 'Snapshot',
                render: (r) => (
                  <div>
                    <Badge
                      tone={
                        r.snapshot_status === 'VALID'
                          ? 'green'
                          : r.snapshot_status === 'STALE'
                          ? 'amber'
                          : 'neutral'
                      }
                    >
                      {r.snapshot_status}
                    </Badge>
                    {r.snapshot_age_hours != null && (
                      <p className="mt-0.5 text-[11px] text-slate-500 tabular-nums">
                        {r.snapshot_age_hours.toFixed(1)}h ago
                      </p>
                    )}
                  </div>
                ),
              },
              {
                key: 'installed_capacity_l',
                label: 'Installed',
                align: 'right',
                render: (r) => fmtLitres(r.installed_capacity_l),
              },
              {
                key: 'available_capacity_l',
                label: 'Available',
                align: 'right',
                render: (r) => <strong>{fmtLitres(r.available_capacity_l)}</strong>,
              },
              {
                key: 'predicted_milk_l',
                label: 'Predicted',
                align: 'right',
                render: (r) => fmtLitres(r.predicted_milk_l),
              },
              {
                key: 'utilization_pct',
                label: 'Utilization',
                align: 'right',
                render: (r) => (
                  <span className="font-semibold tabular-nums">{formatPercent(r.utilization_pct)}</span>
                ),
              },
              {
                key: 'risk_level',
                label: 'Risk',
                render: (r) => <RiskBadge level={r.risk_level} />,
              },
              {
                key: 'risk_reason',
                label: 'Assessment',
                render: (r) => (
                  <span className="block max-w-xs truncate text-xs text-slate-600" title={r.risk_reason}>
                    {r.risk_reason || '—'}
                  </span>
                ),
              },
            ]}
          />
        </Card>
      )}

      <SnapshotModal
        open={snapshotModalOpen}
        onClose={() => setSnapshotModalOpen(false)}
        isAdmin={isAdmin}
        centres={centres}
        defaultCentreId={snapshotCentreId}
        operatorCentre={user?.centre}
        onSaved={loadCapacity}
      />

      <CapacityHistoryDrawer
        centre={historyCentre}
        onClose={() => setHistoryCentre(null)}
      />
    </div>
  )
}
