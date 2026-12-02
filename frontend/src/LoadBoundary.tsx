import { Component, Suspense } from 'react'
import type { ReactNode } from 'react'

type Props = { children: ReactNode; label: string }
// No automatic reload: a deployment or network failure must not interrupt an answer.
export class LoadBoundary extends Component<Props, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    if (this.state.failed) return <section role="alert" className="panel my-6">
      <h2 className="text-xl font-semibold">Could not open {this.props.label}</h2>
      <p className="mt-3 text-slate-300">A connection problem or app update may have interrupted loading. Reload when ready. Saved interviews and previously saved answer drafts remain available; no interview request will be resubmitted automatically.</p>
      <button type="button" className="secondary mt-4" onClick={() => window.location.reload()}>Reload page</button>
      <a href="#setup" className="secondary ml-3 inline-block">Back to practice</a>
    </section>
    return <Suspense fallback={<p role="status" className="panel my-6">Opening {this.props.label}…</p>}>{this.props.children}</Suspense>
  }
}
