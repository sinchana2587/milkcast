const MONTHS_SHORT = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
]

export function formatNumber(value, decimals) {
  if (value === null || value === undefined || value === '') return '—'
  const num = Number(value)
  if (Number.isNaN(num)) return '—'
  const hasExplicit = typeof decimals === 'number'
  return new Intl.NumberFormat('en-US', {
    minimumFractionDigits: hasExplicit ? decimals : 0,
    maximumFractionDigits: hasExplicit ? decimals : 1,
  }).format(num)
}

export function formatLitres(value, unit = 'L', decimals) {
  const formatted = formatNumber(value, decimals)
  if (formatted === '—') return '—'
  return `${formatted} ${unit || 'L'}`
}

export function formatPercent(value, decimals = 1) {
  if (value === null || value === undefined || value === '') return '—'
  const num = Number(value)
  if (Number.isNaN(num)) return '—'
  return `${num.toFixed(decimals)}%`
}

function extractDateParts(input, timezone) {
  if (!input) return null
  const str = String(input).trim()

  // Pure ISO date YYYY-MM-DD — parse without timezone shift
  const pureMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(str)
  if (pureMatch) {
    return {
      year: Number(pureMatch[1]),
      month: Number(pureMatch[2]),
      day: Number(pureMatch[3]),
    }
  }

  const d = new Date(str)
  if (Number.isNaN(d.getTime())) return null

  if (timezone) {
    try {
      const parts = new Intl.DateTimeFormat('en-CA', {
        timeZone: timezone,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      }).formatToParts(d)
      const map = Object.fromEntries(parts.map((p) => [p.type, p.value]))
      return {
        year: Number(map.year),
        month: Number(map.month),
        day: Number(map.day),
        hour: map.hour === '24' ? '00' : map.hour,
        minute: map.minute,
      }
    } catch {
      // Fallback to UTC/local if invalid timezone
    }
  }

  return {
    year: d.getFullYear(),
    month: d.getMonth() + 1,
    day: d.getDate(),
    hour: String(d.getHours()).padStart(2, '0'),
    minute: String(d.getMinutes()).padStart(2, '0'),
  }
}

export function formatDate(input, dateFormat = 'DD MMM YYYY', timezone) {
  const parts = extractDateParts(input, timezone)
  if (!parts) return '—'

  const dd = String(parts.day).padStart(2, '0')
  const mm = String(parts.month).padStart(2, '0')
  const yyyy = String(parts.year)
  const mmm = MONTHS_SHORT[parts.month - 1] || mm

  switch (dateFormat) {
    case 'YYYY-MM-DD':
      return `${yyyy}-${mm}-${dd}`
    case 'MM/DD/YYYY':
      return `${mm}/${dd}/${yyyy}`
    case 'DD-MM-YYYY':
      return `${dd}-${mm}-${yyyy}`
    case 'DD MMM YYYY':
    default:
      return `${dd} ${mmm} ${yyyy}`
  }
}

export function formatDateTime(input, dateFormat = 'DD MMM YYYY', timezone) {
  if (!input) return '—'
  const parts = extractDateParts(input, timezone)
  if (!parts) return '—'
  const dateStr = formatDate(input, dateFormat, timezone)
  if (parts.hour !== undefined && parts.minute !== undefined) {
    return `${dateStr}, ${parts.hour}:${parts.minute}`
  }
  return dateStr
}

const SHIFT_LABELS = {
  MORNING: 'Morning',
  EVENING: 'Evening',
  DAILY: 'Daily',
}

const METHOD_LABELS = {
  COMPARABLE_DAY_AVG: 'Comparable Day Avg',
  ROLLING_AVG: 'Rolling Avg',
  WEEKDAY_ADJUSTED_ROLLING: 'Weekday-Adjusted Rolling',
  SEASONAL_MULTI_FACTOR: 'Seasonal Multi-Factor',
  RANDOM_FOREST: 'Random Forest',
}

export function formatShift(shift) {
  if (!shift) return '—'
  return SHIFT_LABELS[String(shift).toUpperCase()] || shift
}

export function formatMethod(method) {
  if (!method) return '—'
  return METHOD_LABELS[method] || method
}

export function formatAlertType(type) {
  if (!type) return '—'
  return String(type)
    .toLowerCase()
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ')
}

export function addDaysIso(isoDate, days) {
  if (!isoDate) return ''
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate)
  if (!match) return ''
  const d = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])))
  d.setUTCDate(d.getUTCDate() + days)
  return d.toISOString().slice(0, 10)
}

export function getTodayIso() {
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, '0')
  const d = String(now.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}
