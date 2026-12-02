import { lazy } from 'react'
import { LoadBoundary } from './LoadBoundary'

const App = lazy(() => import('./App'))

export function Workspace({ accountId }: { accountId: string }) {
  return <LoadBoundary key={accountId} label="your workspace"><App accountId={accountId} /></LoadBoundary>
}
