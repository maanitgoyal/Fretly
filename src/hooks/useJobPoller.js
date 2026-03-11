import { useEffect, useRef } from 'react'
import { getJob } from '../api/client'
import useJobStore from '../store/jobStore'

const POLL_INTERVAL_MS = 2500

/**
 * Polls GET /api/job/:jobId every 2.5 s and syncs state into the store.
 *
 * Stops automatically when:
 *   - status becomes 'complete' or 'failed'
 *   - the component unmounts
 *   - the stopCondition callback returns true
 *
 * @param {string|null} jobId
 * @param {(job: object) => boolean} [stopCondition]
 */
export default function useJobPoller(jobId, stopCondition) {
  const syncFromBackend = useJobStore(s => s.syncFromBackend)
  const setError        = useJobStore(s => s.setError)
  const intervalRef     = useRef(null)

  useEffect(() => {
    if (!jobId) return

    const poll = async () => {
      try {
        const job = await getJob(jobId)
        syncFromBackend(job)

        const done = ['complete', 'failed'].includes(job.status)
        const stop = stopCondition?.(job) ?? false

        if (done || stop) {
          clearInterval(intervalRef.current)
        }
      } catch (err) {
        setError(err.message)
        clearInterval(intervalRef.current)
      }
    }

    poll() // immediate first poll
    intervalRef.current = setInterval(poll, POLL_INTERVAL_MS)

    return () => clearInterval(intervalRef.current)
  }, [jobId])
}
