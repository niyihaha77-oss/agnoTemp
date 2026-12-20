import { useEffect, useState } from 'react'
import { getHealth } from '../api/client'
import type { Health } from '../api/protocol'

type Connection = { state: 'checking' | 'offline' } | { state: 'ready'; health: Health }

export function useHealth() {
  const [connection, setConnection] = useState<Connection>({ state: 'checking' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(8000)])
    getHealth(signal).then(
      (health) => { if (!controller.signal.aborted) setConnection({ state: 'ready', health }) },
      () => { if (!controller.signal.aborted) setConnection({ state: 'offline' }) },
    )
    return () => controller.abort()
  }, [attempt])

  function retry() {
    setConnection({ state: 'checking' })
    setAttempt((value) => value + 1)
  }

  return { connection, retry }
}
