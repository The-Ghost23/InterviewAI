import { useEffect, useState, useCallback } from 'react'
export function useSlowRequest(active: boolean) {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    if (!active) return
    const timer = setTimeout(() => setSlow(true), 8000)
    return () => { clearTimeout(timer); setSlow(false) }
  }, [active])
  return active && slow
}
export function useCooldown() {
  const [until, setUntil] = useState(0)
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!until) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [until])
  const wait = useCallback((seconds: number) => { const time = Date.now(); setNow(time); setUntil(time + Math.max(0, seconds) * 1000) }, [])
  return { remaining: Math.max(0, Math.ceil((until - now) / 1000)),
    wait }
}
