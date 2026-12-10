import { describe, expect, it } from 'vitest'
import {
  formatDate,
  formatLitres,
  formatMethod,
  formatNumber,
  formatPercent,
  formatShift,
} from '../formatters'

describe('formatters', () => {
  it('formats litres with thousand separators and unit', () => {
    expect(formatLitres(1234)).toBe('1,234 L')
    expect(formatLitres(1234.5)).toBe('1,234.5 L')
    expect(formatLitres(0)).toBe('0 L')
    expect(formatLitres(null)).toBe('—')
    expect(formatLitres(undefined)).toBe('—')
  })

  it('formats numbers and percentages safely', () => {
    expect(formatNumber(42500)).toBe('42,500')
    expect(formatPercent(81.64)).toBe('81.6%')
    expect(formatPercent(null)).toBe('—')
  })

  it('formats ISO dates according to all supported organization date_format settings', () => {
    expect(formatDate('2026-12-09', 'YYYY-MM-DD')).toBe('2026-12-09')
    expect(formatDate('2026-12-09', 'DD-MM-YYYY')).toBe('09-12-2026')
    expect(formatDate('2026-12-09', 'MM/DD/YYYY')).toBe('12/09/2026')
    expect(formatDate('2026-12-09', 'DD MMM YYYY')).toBe('09 Dec 2026')
    expect(formatDate(null)).toBe('—')
  })

  it('formats shift and forecast method labels', () => {
    expect(formatShift('MORNING')).toBe('Morning')
    expect(formatShift('EVENING')).toBe('Evening')
    expect(formatShift('DAILY')).toBe('Daily')
    expect(formatMethod('COMPARABLE_DAY_AVG')).toBe('Comparable Day Avg')
    expect(formatMethod('WEEKDAY_ADJUSTED_ROLLING')).toBe('Weekday-Adjusted Rolling')
  })
})
