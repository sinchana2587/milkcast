import { Badge } from './Badge'

const RISK_MAP = {
  NORMAL: { tone: 'green', label: 'Normal', dot: 'bg-[#16A36A]' },
  WARNING: { tone: 'amber', label: 'Warning', dot: 'bg-[#D69A28]' },
  HIGH_RISK: { tone: 'orange', label: 'High Risk', dot: 'bg-orange-500' },
  OVER_CAPACITY: { tone: 'red', label: 'Over Capacity', dot: 'bg-[#DC5353]' },
  UNKNOWN: { tone: 'neutral', label: 'Capacity data unavailable', dot: 'bg-slate-400' },
}

export function RiskBadge({ level, className = '' }) {
  const cfg = RISK_MAP[level] || RISK_MAP.UNKNOWN
  return (
    <Badge tone={cfg.tone} className={className}>
      <span className={`h-1.5 w-1.5 rounded-full ${cfg.dot}`} aria-hidden="true" />
      {cfg.label}
    </Badge>
  )
}

const SEVERITY_MAP = {
  INFO: { tone: 'teal', label: 'Info' },
  WARNING: { tone: 'amber', label: 'Warning' },
  HIGH: { tone: 'orange', label: 'High' },
  CRITICAL: { tone: 'red', label: 'Critical' },
}

export function SeverityBadge({ severity, className = '' }) {
  const cfg = SEVERITY_MAP[severity] || { tone: 'neutral', label: severity || 'Unknown' }
  return (
    <Badge tone={cfg.tone} className={className}>
      {cfg.label}
    </Badge>
  )
}

const ALERT_STATUS_MAP = {
  OPEN: { tone: 'red', label: 'Open' },
  ACKNOWLEDGED: { tone: 'amber', label: 'Acknowledged' },
  RESOLVED: { tone: 'green', label: 'Resolved' },
}

export function AlertStatusBadge({ status, className = '' }) {
  const cfg = ALERT_STATUS_MAP[status] || { tone: 'neutral', label: status || 'Unknown' }
  return (
    <Badge tone={cfg.tone} className={className}>
      {cfg.label}
    </Badge>
  )
}
