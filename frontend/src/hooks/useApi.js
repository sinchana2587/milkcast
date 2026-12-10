import { useCallback, useEffect, useRef, useState } from 'react'
import { extractApiError } from '../utils/errors'

export function useApi(fetcher, deps = [], { immediate = true } = {}) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(immediate)
  const [error, setError] = useState(null)
  const mountedRef = useRef(true)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  const execute = useCallback(async (...args) => {
    setLoading(true)
    setError(null)
    try {
      const result = await fetcher(...args)
      if (mountedRef.current) {
        setData(result)
      }
      return result
    } catch (err) {
      const parsed = extractApiError(err)
      if (mountedRef.current) {
        setError(parsed)
      }
      throw parsed
    } finally {
      if (mountedRef.current) {
        setLoading(false)
      }
    }
  }, deps) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (immediate) {
      execute().catch(() => {})
    }
  }, [execute, immediate])

  return { data, setData, loading, error, refetch: execute }
}
