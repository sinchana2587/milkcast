import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Building2, MapPin, ThermometerSnowflake, Users } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  KpiCard,
  PageHeader,
  PageLoader,
  RiskBadge,
  Table,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { capacityService } from '../../services/capacityService'
import { centresService } from '../../services/centresService'
import { extractApiError } from '../../utils/errors'
import { formatPercent, formatShift } from '../../utils/formatters'

export function CentreDetailPage() {
  const { id } = useParams()
  const { user } = useAuth()
  const { fmtDate, fmtDateTime, fmtLitres } = useSettings()
  const basePath = user?.role === 'ADMIN' ? '/admin' : '/manager'

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [centre, setCentre] = useState(null)
  const [capacity, setCapacity] = useState(null)
  const [forecasts, setForecasts] = useState([])
  const [collections, setCollections] = useState([])
  const [snapshots, setSnapshots] = useState([])

  const loadCentre = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [c, cap, fc, col, hist] = await Promise.all([
        centresService.getCentre(id),
        centresService.getCentreCapacity(id),
        centresService.getCentreForecast(id),
        centresService.getCentreCollections(id, { page: 1, page_size: 10, sort_by: 'collection_date', sort_dir: 'desc' }),
        capacityService.getHistory(id),
      ])
      setCentre(c)
      setCapacity(cap)
      setForecasts(fc?.forecasts || [])
      setCollections(col?.items || [])
      setSnapshots(hist?.items || [])
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    loadCentre()
  }, [loadCentre])

  if (loading) return <PageLoader label="Loading centre profile..." />
  if (error) return <ErrorState error={error} onRetry={loadCentre} />
  if (!centre) return <EmptyState title="Centre not found" />

  return (
    <div className="space-y-6">
      <PageHeader
        title={`${centre.name} (${centre.centre_code})`}
        subtitle={[centre.location, centre.district, centre.state].filter(Boolean).join(', ') || 'Location details not specified'}
        breadcrumbs={[
          { label: 'Dashboard', to: basePath },
          { label: 'Collection Centres', to: `${basePath}/centres` },
          { label: centre.centre_code },
        ]}
        actions={
          <>
            <Link to={`${basePath}/centres`}>
              <Button variant="outline" size="sm">
                <ArrowLeft className="h-4 w-4" />
                Back to Centres
              </Button>
            </Link>
            <Badge tone={centre.is_active ? 'green' : 'neutral'}>
              {centre.is_active ? 'Active' : 'Inactive'}
            </Badge>
          </>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Installed Capacity"
          value={fmtLitres(centre.installed_capacity_l)}
          subtitle="Total chilling tank volume"
          icon={Building2}
          tone="teal"
        />
        <KpiCard
          label="Available Capacity"
          value={fmtLitres(capacity?.available_capacity_l)}
          subtitle={
            capacity?.snapshot_status === 'MISSING'
              ? 'No tank snapshot recorded'
              : `Snapshot ${capacity?.snapshot_status} (${capacity?.snapshot_age_hours?.toFixed?.(1) ?? '—'}h ago)`
          }
          icon={ThermometerSnowflake}
          tone={capacity?.snapshot_status === 'VALID' ? 'green' : 'amber'}
        />
        <KpiCard
          label="Target Prediction"
          value={fmtLitres(capacity?.predicted_milk_l)}
          subtitle={
            capacity?.target_date
              ? `${fmtDate(capacity.target_date)} · ${formatPercent(capacity.utilization_pct)} util`
              : 'No target forecast'
          }
          icon={MapPin}
          tone="default"
        />
        <KpiCard
          label="Assigned Operators"
          value={centre.operators?.length ?? 0}
          subtitle={centre.operators?.map((o) => o.name).join(', ') || 'None assigned'}
          icon={Users}
          tone="default"
        />
      </div>

      {capacity && (
        <Card>
          <CardBody className="flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2.5">
                <span className="text-sm font-semibold text-slate-900">Capacity Risk Assessment</span>
                <RiskBadge level={capacity.risk_level} />
              </div>
              <p className="text-xs text-slate-600">{capacity.risk_reason}</p>
            </div>
            <div className="flex items-center gap-6 text-xs tabular-nums">
              <div>
                <span className="text-slate-500">Occupied:</span>{' '}
                <strong className="text-slate-900">{fmtLitres(capacity.occupied_capacity_l)}</strong>
              </div>
              <div>
                <span className="text-slate-500">Unavailable:</span>{' '}
                <strong className="text-slate-900">{fmtLitres(capacity.unavailable_capacity_l)}</strong>
              </div>
              {capacity.excess_l > 0 && (
                <div className="text-[#DC5353]">
                  <span>Projected Excess:</span>{' '}
                  <strong>{fmtLitres(capacity.excess_l)}</strong>
                </div>
              )}
            </div>
          </CardBody>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Latest Forecasts</CardTitle>
            <CardDescription>Upcoming volume predictions for {centre.name}</CardDescription>
          </CardHeader>
          <Table
            columns={[
              { key: 'target_date', label: 'Target Date', render: (r) => fmtDate(r.target_date) },
              { key: 'shift', label: 'Shift', render: (r) => formatShift(r.shift) },
              { key: 'predicted_litres', label: 'Predicted', align: 'right', render: (r) => <strong>{fmtLitres(r.predicted_litres)}</strong> },
              { key: 'model_name', label: 'Method', render: (r) => <span className="text-xs">{r.method_label || r.model_name}</span> },
            ]}
            rows={forecasts}
            emptyMessage="No upcoming forecasts for this centre."
          />
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent Collections</CardTitle>
            <CardDescription>Last 10 recorded milk arrivals</CardDescription>
          </CardHeader>
          <Table
            columns={[
              { key: 'collection_date', label: 'Date', render: (r) => fmtDate(r.collection_date) },
              { key: 'shift', label: 'Shift', render: (r) => formatShift(r.shift) },
              { key: 'quantity_l', label: 'Volume', align: 'right', render: (r) => <strong>{fmtLitres(r.quantity_l)}</strong> },
              { key: 'recorded_by_name', label: 'Recorded By', render: (r) => r.recorded_by_name || '—' },
            ]}
            rows={collections}
            emptyMessage="No collection records yet."
          />
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent Capacity Snapshots</CardTitle>
          <CardDescription>Historical tank availability readings</CardDescription>
        </CardHeader>
        <Table
          columns={[
            { key: 'snapshot_time', label: 'Timestamp', render: (r) => fmtDateTime(r.snapshot_time) },
            { key: 'occupied_capacity_l', label: 'Occupied', align: 'right', render: (r) => fmtLitres(r.occupied_capacity_l) },
            { key: 'unavailable_capacity_l', label: 'Unavailable', align: 'right', render: (r) => fmtLitres(r.unavailable_capacity_l) },
            { key: 'available_capacity_l', label: 'Available', align: 'right', render: (r) => <strong>{fmtLitres(r.available_capacity_l)}</strong> },
            { key: 'recorded_by_name', label: 'Recorded By', render: (r) => r.recorded_by_name || '—' },
            { key: 'notes', label: 'Notes', render: (r) => r.notes || '—' },
          ]}
          rows={snapshots.slice(0, 10)}
          emptyMessage="No capacity snapshots recorded for this centre."
        />
      </Card>
    </div>
  )
}
