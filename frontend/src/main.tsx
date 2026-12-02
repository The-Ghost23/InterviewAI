import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './App.css'
import { Workspace } from './Workspace'
import { AuthGate } from './AuthGate'


createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AuthGate>{session => <Workspace key={session.user.id} accountId={session.user.id} />}</AuthGate>
  </StrictMode>,
)
