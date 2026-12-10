import { useEffect, useState } from 'react'
import { centresService } from '../services/centresService'

/**
 * Loads collection centres once for filter/form dropdowns when `enabled` is true.
 * Returns an empty list cleanly for operator accounts that cannot browse all centres.
 */
export function useCentresList({ activeOnly = false, enabled = true } = {}) {
  const [centres, setCentres] = useState([])

  useEffect(() => {
    if (!enabled) {
      setCentres([])
      return
    }
    let cancelled = false
    centresService
      .listCentres({
        page_size: 100,
        sort_by: 'name',
        sort_dir: 'asc',
        ...(activeOnly ? { is_active: true } : {}),
      })
      .then((res) => {
        if (!cancelled) {
          setCentres(res?.items || [])
        }
      })
      .catch(() => {
        if (!cancelled) {
          setCentres([])
        }
      })
    return () => {
      cancelled = true
    }
  }, [activeOnly, enabled])

  return centres
}
