import { useState } from 'react'
const PREFIX = 'interviewai-answer:'
export function clearAccountDrafts(accountId: string) {
  try {
    for (const key of Object.keys(sessionStorage)) if (key.startsWith(`${PREFIX}${accountId}:`)) sessionStorage.removeItem(key)
  } catch { /* Storage can be disabled; typed answers still work in memory. */ }
}
function read(key: string) { try { return key ? sessionStorage.getItem(key) || '' : '' } catch { return '' } }
export function useAnswerDraft(accountId: string, sessionId: string, question: number) {
  const key = accountId ? `${PREFIX}${accountId}:${sessionId}:${question}` : ''
  const [draft, setDraft] = useState(() => ({ key, text: read(key) }))
  const answer = draft.key === key ? draft.text : read(key)
  function setAnswer(text: string) {
    setDraft({ key, text })
    try { if (key) { if (text) sessionStorage.setItem(key, text); else sessionStorage.removeItem(key) } } catch { /* In-memory fallback. */ }
  }
  return { answer, setAnswer, clear: () => setAnswer('') }
}

export function clearInterviewDrafts(accountId: string, sessionId: string) {
  try {
    const prefix = `${PREFIX}${accountId}:${sessionId}:`
    for (const key of Object.keys(sessionStorage)) if (key.startsWith(prefix)) sessionStorage.removeItem(key)
  } catch { /* Browser storage can be blocked. */ }
}
