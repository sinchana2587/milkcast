import { describe, expect, it } from 'vitest'
import { extractApiError, getFieldErrors } from '../errors'

describe('error extraction utilities', () => {
  it('handles network errors when response is missing', () => {
    const res = extractApiError({ message: 'Network Error' })
    expect(res.code).toBe('NETWORK_ERROR')
    expect(res.isNetworkError).toBe(true)
    expect(res.message).toMatch(/Cannot reach the server/i)
  })

  it('extracts structured API errors and field-level validation details', () => {
    const err = {
      response: {
        status: 422,
        data: {
          error: {
            code: 'VALIDATION_ERROR',
            message: 'One or more fields are invalid',
            details: [
              { field: 'quantity_l', message: 'Must be greater than or equal to 0', type: 'greater_than_equal' },
              { field: 'reason', message: 'String should have at least 5 characters', type: 'string_too_short' },
            ],
          },
        },
      },
    }

    const parsed = extractApiError(err)
    expect(parsed.code).toBe('VALIDATION_ERROR')
    expect(parsed.status).toBe(422)
    expect(parsed.fieldErrors).toEqual({
      quantity_l: 'Must be greater than or equal to 0',
      reason: 'String should have at least 5 characters',
    })
  })

  it('handles 429 RATE_LIMITED and 503 DATABASE_UNAVAILABLE gracefully', () => {
    const rateErr = extractApiError({
      response: { status: 429, data: { error: { code: 'RATE_LIMITED', message: 'Slow down' } } },
    })
    expect(rateErr.code).toBe('RATE_LIMITED')
    expect(rateErr.message).toBe('Slow down')

    const dbErr = extractApiError({
      response: { status: 503, data: { error: { code: 'DATABASE_UNAVAILABLE', message: 'DB offline' } } },
    })
    expect(dbErr.code).toBe('DATABASE_UNAVAILABLE')
    expect(dbErr.message).toBe('DB offline')
  })

  it('returns empty map when details is not an array', () => {
    expect(getFieldErrors(null)).toEqual({})
    expect(getFieldErrors({ existing_id: 12 })).toEqual({})
  })
})
