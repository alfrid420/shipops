import React, { useEffect, useState } from 'react'
import { api, login, logout, getUser } from './api.js'

const DEMO_LOGINS = [
  ['admin@shipops.demo', 'Admin', 'Can deploy, roll back, manage config'],
  ['operator@shipops.demo', 'Operator', 'Can run health checks, sync releases, resolve incidents'],
  ['viewer@shipops.demo', 'Viewer', 'Read-only'],
]
const DEMO_PASSWORD = 'demo1234'

function fmtTime(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString()
}

function fmtAgo(iso) {
  if (!iso) return '—'
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000))
  if (s < 60) return `${s}s ago`
  if (s < 3600) return `${Math.floor(s / 60)}m ago`
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`
  return `${Math.floor(s / 86400)}d ago`
}

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }
  static getDerivedStateFromError(error) {
    return { error }
  }
  render() {
    if (this.state.error) {
      return (
        <div className="panel" style={{ margin: 24 }}>
          <h2>Something went wrong in this view</h2>
          <p className="muted">The app itself is still running — this panel caught the error.</p>
          <pre>{String(this.state.error && this.state.error.message || this.state.error)}</pre>
          <button className="primary" onClick={() => window.location.reload()}>Reload</button>
          <button className="ghost-btn" onClick={() => this.setState({ error: null })}>Dismiss</button>
        </div>
      )
    }
    return this.props.children
  }
}

function StatusBadge({ value }) {
  const map = {
    healthy: 'ok', ok: 'ok', live: 'ok', succeeded: 'ok',
    down: 'bad', failed: 'bad', blocked: 'bad',
    degraded: 'warn', pending: 'muted', future: 'muted',
    running: 'run', skipped: 'muted', open: 'bad',
  }
  return <span className={`badge ${map[value] || 'muted'}`}>{value}</span>
}

function LoginForm({ onLogin, onBack, busy, setBusy, error, setError }) {
  const [email, setEmail] = useState('operator@shipops.demo')
  const [password, setPassword] = useState(DEMO_PASSWORD)
  async function submit(e) {
    e.preventDefault()
    if (busy) return
    setError('')
    setBusy(true)
    try {
      const user = await login(email, password)
      onLogin(user)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="login-wrap">
      <form className="card login-card" onSubmit={submit}>
        <h1>ShipOps</h1>
        <p className="muted">Deployment &amp; monitoring — sign in to your console.</p>
        <label>Email<input value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        {error && <p className="error">{error}</p>}
        <button type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <p className="muted small">Demo: operator@shipops.demo / demo1234 (also admin@, viewer@shipops.demo)</p>
        {onBack && <p className="muted small"><a href="#" onClick={(e) => { e.preventDefault(); onBack() }}>← Back to site</a></p>}
      </form>
    </div>
  )
}

function Landing({ onLogin, onSignIn, stats, statsError }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function launchDemo() {
    setBusy(true)
    setError('')
    try {
      const user = await login('admin@shipops.demo', DEMO_PASSWORD)
      onLogin(user)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div>
      <section className="hero">
        <div>
          <p className="kicker">DEPLOYMENT &amp; MONITORING CONSOLE</p>
          <h1>Ship it. Watch it. Roll it back.</h1>
          <p className="lede">
            ShipOps is the deployment console for this whole ecosystem. It watches every
            live service with real health checks, tracks real releases from GitHub, and
            runs deployment pipelines — honestly labelled when a step is simulated.
          </p>
          <button className="primary" onClick={launchDemo} disabled={busy}>
            {busy ? 'Opening demo…' : 'Launch live demo →'}
          </button>
          <button className="ghost-btn" onClick={onSignIn}>Sign in</button>
          {error && <p className="error">{error}</p>}
          <p className="lede small" style={{ marginTop: 14 }}>
            One click signs you in as Ada Admin — the demo account that can deploy and roll back.
            The backend may take ~60s to wake on the free tier.
          </p>
        </div>
        <div className="panel stats-panel">
          <h3>Live right now</h3>
          {statsError ? (
            <p className="muted">Stats are waking up — the free-tier backend sleeps when idle. Try again in a moment.</p>
          ) : !stats ? (
            <p className="muted">Loading live stats…</p>
          ) : (
            <div className="stat-grid">
              <div><b>{stats.services_healthy}/{stats.services_live}</b><span>services healthy</span></div>
              <div><b>{stats.avg_uptime_24h == null ? '—' : `${stats.avg_uptime_24h}%`}</b><span>avg uptime (24h)</span></div>
              <div><b>{stats.deployments_total}</b><span>deployments run</span></div>
              <div><b>{stats.open_incidents}</b><span>open incidents</span></div>
            </div>
          )}
          <p className="muted small">Overall: {stats ? <StatusBadge value={stats.overall_status} /> : '…'}</p>
          <div className="truth-box">
            <b>What is real here — and what is simulated.</b>
            <ul>
              <li><b>Real:</b> health checks (live HTTP requests), uptime &amp; latency, releases (real GitHub commits), the verify step of every pipeline.</li>
              <li><b>Simulated:</b> the build / push / deploy stages. ShipOps has no Render or Vercel API access on the free tier, so no real deploy ever happens — every simulated step is labelled <code>[simulated]</code> in the logs.</li>
            </ul>
          </div>
        </div>
      </section>
      <section className="story">
        <h2>The demo in six steps</h2>
        <ol>
          <li><b>Check the fleet.</b><br />Five live services, real health checks, real uptime. Green means the last real check passed.</li>
          <li><b>Sync releases.</b><br />Pull the real commits from GitHub — each one is a release candidate with its SHA and message.</li>
          <li><b>Deploy one (simulated).</b><br />Watch the pipeline: fetch, gate, build, push, deploy — then a REAL health check verifies it.</li>
          <li><b>Break the verify step.</b><br />Tick the demo box and deploy again: the verify stage fails on purpose and the release is blocked.</li>
          <li><b>Simulate an outage.</b><br />Flip a service to “simulated down”: checks fail, an incident opens, uptime is untouched — simulated rows never count.</li>
          <li><b>Roll back.</b><br />Redeploy the previous known-good release and watch it become current again.</li>
        </ol>
      </section>
      <section className="story">
        <h2>Try it as any role</h2>
        <table>
          <thead><tr><th>Login</th><th>Role</th><th>Can do</th></tr></thead>
          <tbody>
            {DEMO_LOGINS.map(([email, role, can]) => (
              <tr key={email}><td className="mono">{email}</td><td>{role}</td><td>{can}</td></tr>
            ))}
          </tbody>
        </table>
        <p className="muted small">Password for all demo accounts: <code>demo1234</code></p>
      </section>
      <footer>
        ShipOps deploys and watches OpsBridge, IntegrationHub, QualityGate and ClientOps — one connected ecosystem.
        Deployments here are simulated (no cloud API access on the free tier); health checks and releases are real.
      </footer>
    </div>
  )
}

function ServiceCard({ service, onCheckNow, onToggleSim, busy }) {
  const last = service.last_check
  return (
    <div className="panel service-card">
      <div className="card-head">
        <div>
          <b>{service.name}</b> <span className="muted">· {service.kind} · {service.environment}</span>
          <div className="muted small mono">{service.live_url}</div>
        </div>
        {service.status === 'live'
          ? (last ? <StatusBadge value={last.ok ? 'healthy' : 'down'} /> : <StatusBadge value="pending" />)
          : <StatusBadge value={service.status} />}
      </div>
      {service.status === 'live' ? (
        <div className="stat-row">
          <span>Uptime 24h <b>{service.uptime_pct == null ? '—' : `${service.uptime_pct}%`}</b></span>
          <span>p50 <b>{service.p50_ms == null ? '—' : `${service.p50_ms} ms`}</b></span>
          <span>p95 <b>{service.p95_ms == null ? '—' : `${service.p95_ms} ms`}</b></span>
          <span>Last check <b>{last ? fmtAgo(last.checked_at) : 'never'}</b></span>
        </div>
      ) : (
        <p className="muted">
          {service.status === 'pending'
            ? 'Slot: built, not hosted yet. Nothing to check until it has a live URL.'
            : 'Slot: this project does not exist yet. Reserved for the ecosystem.'}
        </p>
      )}
      {service.simulate_down && <p className="warn-box">SIMULATED OUTAGE is on — checks record a simulated failure. The real service is untouched.</p>}
      {service.status === 'live' && (
        <div className="card-actions">
          <button onClick={() => onCheckNow(service.id)} disabled={busy}>Check now</button>
          <button onClick={() => onToggleSim(service)} disabled={busy}>
            {service.simulate_down ? 'Stop simulated outage' : 'Simulate outage'}
          </button>
        </div>
      )}
    </div>
  )
}

function Dashboard({ data, refresh, busy, onCheckNow, onToggleSim }) {
  if (!data) return <div className="panel"><p className="muted">Loading dashboard…</p></div>
  const banner = data.overall_status === 'healthy'
    ? <div className="banner ok">All live services healthy — last real checks passed.</div>
    : data.overall_status === 'down'
      ? <div className="banner bad">A live service is DOWN — see incidents below.</div>
      : data.overall_status === 'degraded'
        ? <div className="banner warn">Degraded — a service had failures in the last 24 hours.</div>
        : <div className="banner muted-b">No health data yet — checks start running on their own.</div>
  return (
    <div>
      {banner}
      <div className="stat-row big">
        <span><b>{data.services_healthy}/{data.services_live}</b> healthy</span>
        <span>Avg uptime 24h <b>{data.avg_uptime_24h == null ? '—' : `${data.avg_uptime_24h}%`}</b></span>
        <span><b>{data.open_incidents}</b> open incidents</span>
        <button onClick={refresh} disabled={busy}>{busy ? 'Refreshing…' : 'Refresh'}</button>
      </div>
      <h2>Services</h2>
      <div className="grid">
        {data.services.map((s) => (
          <ServiceCard key={s.id} service={s} onCheckNow={onCheckNow} onToggleSim={onToggleSim} busy={busy} />
        ))}
      </div>
      <h2>Recent deployments</h2>
      {data.recent_deployments.length === 0
        ? <div className="panel"><p className="muted">No deployments yet — run your first one from Releases. Deployments here are simulated pipelines with a real verify step.</p></div>
        : <DeployTable deployments={data.recent_deployments} />}
      <h2>Open incidents</h2>
      {data.open_incident_list.length === 0
        ? <div className="panel"><p className="muted">No open incidents. Flip “Simulate outage” on a service to watch one open.</p></div>
        : <IncidentTable incidents={data.open_incident_list} />}
    </div>
  )
}

function DeployTable({ deployments, onOpen }) {
  return (
    <table>
      <thead><tr><th>Project</th><th>Commit</th><th>Kind</th><th>Status</th><th>Started</th><th>Duration</th><th></th></tr></thead>
      <tbody>
        {deployments.map((d) => (
          <tr key={d.id}>
            <td>{d.project}</td>
            <td className="mono">{d.commit_sha.slice(0, 7)}</td>
            <td>{d.kind}</td>
            <td><StatusBadge value={d.status} /> {d.current && <span className="badge ok">current</span>}</td>
            <td>{fmtTime(d.started_at)}</td>
            <td>{d.duration_ms == null ? '—' : `${(d.duration_ms / 1000).toFixed(1)}s`}</td>
            <td>{onOpen && <button onClick={() => onOpen(d.id)}>Open</button>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function IncidentTable({ incidents, onResolve, user }) {
  return (
    <table>
      <thead><tr><th>Service</th><th>Kind</th><th>Started</th><th>Failures</th><th>Note</th><th></th></tr></thead>
      <tbody>
        {incidents.map((i) => (
          <tr key={i.id}>
            <td>{i.service_name || `#${i.service_id}`}</td>
            <td><StatusBadge value={i.kind} /></td>
            <td>{fmtTime(i.started_at)}</td>
            <td>{i.failure_count}</td>
            <td className="muted">{i.note || '—'}</td>
            <td>{onResolve && user && user.role !== 'viewer' && i.resolved_at == null && (
              <button onClick={() => onResolve(i.id)}>Resolve</button>
            )}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function ReleasesView({ projects, onDeploy, user, busy, onSync, syncBusy }) {
  const [project, setProject] = useState('opsbridge')
  const [breakVerify, setBreakVerify] = useState(false)
  const [deploying, setDeploying] = useState(null)
  const [deployMsg, setDeployMsg] = useState('')
  const current = projects.find((p) => p.project === project)
  async function deploy(releaseId) {
    if (user.role !== 'admin') return
    setDeploying(releaseId)
    setDeployMsg('')
    try {
      const dep = await api('/api/deployments', { method: 'POST', body: { release_id: releaseId, break_verify: breakVerify } })
      let done = dep
      for (let i = 0; i < 30; i++) {
        await new Promise((r) => setTimeout(r, 1000))
        done = await api(`/api/deployments/${dep.id}`)
        if (done.status !== 'running') break
      }
      setDeployMsg(done.status === 'succeeded'
        ? `Deployment succeeded (simulated) — commit ${done.commit_sha.slice(0, 7)} is now current. Verify was a real health check.`
        : `Deployment ${done.status}: ${done.gate_note || ''}`)
      setDeploying(null)
      onDeploy()
    } catch (err) {
      setDeployMsg(err.message)
      setDeploying(null)
    }
  }
  return (
    <div>
      <div className="tabs">
        {projects.map((p) => (
          <button key={p.project} className={p.project === project ? 'tab active' : 'tab'} onClick={() => setProject(p.project)}>
            {p.project} {p.status !== 'live' && <span className="badge muted">{p.status}</span>}
          </button>
        ))}
      </div>
      {current && (
        <div>
          <p className="muted">
            Repo: <span className="mono">{current.repo || '—'}</span> · Current release:{' '}
            <span className="mono">{current.current_sha || '—'}</span>{' '}
            {current.current_source === 'auto-deploy-assumption' && <span className="muted">(assumed live — Render/Vercel auto-deploy on push; no deployment has run yet)</span>}
            {current.current_source === 'deployment' && <span className="muted">(set by a ShipOps deployment)</span>}
          </p>
          <p>
            <button onClick={() => onSync(current.project)} disabled={syncBusy || current.status !== 'live'}>
              {syncBusy ? 'Syncing from GitHub…' : 'Sync releases from GitHub'}
            </button>{' '}
            <label className="muted small">
              <input type="checkbox" checked={breakVerify} onChange={(e) => setBreakVerify(e.target.checked)} /> Break the verify step (demo — the deployment will fail on purpose)
            </label>
          </p>
          {deployMsg && <div className="panel"><p>{deployMsg}</p></div>}
          {current.releases.length === 0
            ? <div className="panel"><p className="muted">No releases synced yet — press “Sync releases from GitHub”.</p></div>
            : (
              <table>
                <thead><tr><th>Commit</th><th>Message</th><th>Author</th><th>Committed</th><th></th></tr></thead>
                <tbody>
                  {current.releases.map((r) => (
                    <tr key={r.id}>
                      <td className="mono">{r.short_sha}</td>
                      <td>{r.message}</td>
                      <td>{r.author || '—'}</td>
                      <td>{fmtTime(r.committed_at)}</td>
                      <td>
                        {user.role === 'admin' && current.status === 'live' && (
                          <button onClick={() => deploy(r.id)} disabled={deploying != null}>
                            {deploying === r.id ? 'Deploying… (simulated)' : 'Deploy'}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          <p className="muted small">Deploy runs a simulated pipeline (build/push/deploy are simulated; the verify step is a real health check). Admins only.</p>
        </div>
      )}
    </div>
  )
}

function DeploymentDetail({ dep, releases, onRollback, user }) {
  const [targetId, setTargetId] = useState('')
  const [rolling, setRolling] = useState(false)
  const [msg, setMsg] = useState('')
  if (!dep) return <div className="panel"><p className="muted">Pick a deployment to see its stages and logs.</p></div>
  const older = releases.filter((r) => r.project === dep.project && r.commit_sha !== dep.commit_sha)
  async function rollback() {
    if (!targetId || user.role !== 'admin') return
    setRolling(true)
    setMsg('')
    try {
      const rb = await api(`/api/deployments/${dep.id}/rollback`, { method: 'POST', body: { release_id: Number(targetId) } })
      let done = rb
      for (let i = 0; i < 30; i++) {
        await new Promise((r) => setTimeout(r, 1000))
        done = await api(`/api/deployments/${rb.id}`)
        if (done.status !== 'running') break
      }
      setMsg(done.status === 'succeeded'
        ? `Rollback succeeded (simulated) — ${done.commit_sha.slice(0, 7)} is current again.`
        : `Rollback ${done.status}: ${done.gate_note || ''}`)
      onRollback()
    } catch (err) {
      setMsg(err.message)
    } finally {
      setRolling(false)
    }
  }
  return (
    <div className="panel">
      <h3>Deployment #{dep.id} — {dep.project} <span className="mono">{dep.commit_sha.slice(0, 7)}</span></h3>
      <p><StatusBadge value={dep.status} /> <span className="badge muted">{dep.mode}</span> <span className="badge muted">{dep.kind}</span> {dep.current && <span className="badge ok">current</span>}</p>
      <p className="muted">{dep.commit_message} · by {dep.actor_email || '—'} · {fmtTime(dep.started_at)} · {dep.duration_ms == null ? 'running…' : `${(dep.duration_ms / 1000).toFixed(1)}s`}</p>
      {dep.gate_note && <p><b>Gate:</b> {dep.gate_note}</p>}
      <ol className="stages">
        {['fetch', 'gate', 'build', 'push', 'deploy', 'verify'].map((stage) => {
          const logs = dep.logs.filter((l) => l.stage === stage)
          if (logs.length === 0) return null
          const failed = logs.some((l) => l.level === 'error')
          return (
            <li key={stage} className={failed ? 'stage bad' : 'stage ok'}>
              <b>{stage}</b>
              {logs.map((l) => (
                <div key={l.seq} className={`log-line ${l.level}`}>
                  <span className="mono">[{l.stage}]</span> {l.message}
                </div>
              ))}
            </li>
          )
        })}
      </ol>
      {dep.status === 'succeeded' && user.role === 'admin' && older.length > 0 && (
        <div className="rollback-box">
          <b>Roll back to a previous release</b>
          <p className="muted small">Simulated rollback: redeploys the old image (simulated) and verifies with a real health check.</p>
          <select value={targetId} onChange={(e) => setTargetId(e.target.value)}>
            <option value="">Choose an older release…</option>
            {older.map((r) => <option key={r.id} value={r.id}>{r.short_sha} — {r.message}</option>)}
          </select>{' '}
          <button onClick={rollback} disabled={!targetId || rolling}>{rolling ? 'Rolling back… (simulated)' : 'Roll back'}</button>
        </div>
      )}
      {msg && <p>{msg}</p>}
    </div>
  )
}

function ServicesView({ services, onCheckNow, onToggleSim, busy, user }) {
  const [selectedId, setSelectedId] = useState(null)
  const [checks, setChecks] = useState([])
  const [config, setConfig] = useState([])
  const [newKey, setNewKey] = useState('')
  const [newVal, setNewVal] = useState('')
  const [msg, setMsg] = useState('')
  const selected = services.find((s) => s.id === selectedId)
  useEffect(() => {
    let alive = true
    async function load() {
      if (!selected) return
      try {
        const [c, cfg] = await Promise.all([
          api(`/api/services/${selected.id}/checks?limit=20`),
          api(`/api/projects/${selected.project}/config`),
        ])
        if (alive) { setChecks(c); setConfig(cfg) }
      } catch { /* keep previous */ }
    }
    load()
    return () => { alive = false }
  }, [selectedId])
  async function saveVar() {
    if (!newKey || !newVal) return
    setMsg('')
    try {
      await api(`/api/projects/${selected.project}/config`, { method: 'POST', body: { key: newKey, value: newVal } })
      setNewKey(''); setNewVal('')
      setConfig(await api(`/api/projects/${selected.project}/config`))
      setMsg('Saved — value is encrypted at rest and never shown in full.')
    } catch (err) { setMsg(err.message) }
  }
  return (
    <div>
      <div className="grid">
        {services.map((s) => (
          <div key={s.id} onClick={() => setSelectedId(s.id)} style={{ cursor: 'pointer' }}>
            <ServiceCard service={s} onCheckNow={onCheckNow} onToggleSim={onToggleSim} busy={busy} />
          </div>
        ))}
      </div>
      {selected && (
        <div className="panel">
          <h3>{selected.name} — recent checks</h3>
          {checks.length === 0
            ? <p className="muted">No checks recorded yet.</p>
            : (
              <table>
                <thead><tr><th>When</th><th>Status</th><th>Latency</th><th>Result</th></tr></thead>
                <tbody>
                  {checks.map((c) => (
                    <tr key={c.id}>
                      <td>{fmtTime(c.checked_at)}</td>
                      <td>{c.status_code == null ? '—' : c.status_code}</td>
                      <td>{c.latency_ms == null ? '—' : `${c.latency_ms} ms`}</td>
                      <td>
                        <StatusBadge value={c.ok ? 'ok' : 'failed'} />{' '}
                        {c.simulated && <span className="badge warn">simulated</span>}{' '}
                        <span className="muted small">{c.error || ''}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          <h3>Config vars — {selected.project} <span className="muted small">(values encrypted, shown masked)</span></h3>
          {config.length === 0
            ? <p className="muted">No config vars for this project.</p>
            : (
              <table>
                <thead><tr><th>Key</th><th>Value</th><th>Updated</th></tr></thead>
                <tbody>
                  {config.map((v) => (
                    <tr key={v.id}><td className="mono">{v.key}</td><td className="mono">{v.masked_value}</td><td>{fmtTime(v.updated_at)}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
          {user && user.role === 'admin' && (
            <p>
              <input placeholder="KEY" value={newKey} onChange={(e) => setNewKey(e.target.value)} />{' '}
              <input placeholder="value (stored encrypted)" value={newVal} onChange={(e) => setNewVal(e.target.value)} />{' '}
              <button onClick={saveVar}>Save var</button>
            </p>
          )}
          {msg && <p>{msg}</p>}
        </div>
      )}
    </div>
  )
}

export default function App() {
  const [user, setUser] = useState(getUser())
  const [view, setView] = useState('dashboard')
  const [showLogin, setShowLogin] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [stats, setStats] = useState(null)
  const [statsError, setStatsError] = useState(false)
  const [dashboard, setDashboard] = useState(null)
  const [projects, setProjects] = useState([])
  const [deployments, setDeployments] = useState([])
  const [incidents, setIncidents] = useState([])
  const [audit, setAudit] = useState([])
  const [selectedDep, setSelectedDep] = useState(null)

  useEffect(() => {
    let alive = true
    api('/api/public/stats', { auth: false })
      .then((s) => { if (alive) setStats(s) })
      .catch(() => { if (alive) setStatsError(true) })
    return () => { alive = false }
  }, [])

  async function loadAll() {
    setBusy(true)
    try {
      const [d, p, deps, inc] = await Promise.all([
        api('/api/dashboard'),
        api('/api/projects'),
        api('/api/deployments?limit=20'),
        api('/api/incidents'),
      ])
      setDashboard(d)
      setProjects(p)
      setDeployments(deps)
      setIncidents(inc)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (!user) return
    let alive = true
    loadAll()
    const t = setInterval(() => { if (alive) loadAll() }, 30000)
    return () => { alive = false; clearInterval(t) }
  }, [user])

  async function openDeployment(id) {
    try {
      const dep = await api(`/api/deployments/${id}`)
      setSelectedDep(dep)
      setView('deployments')
    } catch (err) { setError(err.message) }
  }

  async function refreshDeploymentDetail() {
    if (!selectedDep) return
    try { setSelectedDep(await api(`/api/deployments/${selectedDep.id}`)) } catch { /* keep */ }
  }

  async function checkNow(id) {
    setBusy(true)
    try {
      await api(`/api/services/${id}/check-now`, { method: 'POST' })
      await loadAll()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  async function toggleSim(service) {
    setBusy(true)
    try {
      await api(`/api/services/${service.id}/simulate`, { method: 'POST', body: { simulate_down: !service.simulate_down } })
      await loadAll()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  async function syncReleases(project) {
    setBusy(true)
    try {
      await api('/api/releases/sync', { method: 'POST', body: { project } })
      await loadAll()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  async function resolveIncident(id) {
    try {
      await api(`/api/incidents/${id}/resolve`, { method: 'POST' })
      await loadAll()
    } catch (err) { setError(err.message) }
  }

  async function loadAudit() {
    try { setAudit(await api('/api/audit')) } catch (err) { setError(err.message) }
  }

  function signOut() {
    logout()
    setUser(null)
    setShowLogin(false)
    setDashboard(null)
  }

  if (!user) {
    if (showLogin) {
      return (
        <ErrorBoundary>
          <div className="wrap">
            <LoginForm onLogin={setUser} onBack={() => setShowLogin(false)} busy={busy} setBusy={setBusy} error={error} setError={setError} />
          </div>
        </ErrorBoundary>
      )
    }
    return (
      <ErrorBoundary>
        <div className="wrap">
          <header><b>ShipOps</b><span>Deployment &amp; monitoring console</span></header>
          <Landing onLogin={setUser} onSignIn={() => setShowLogin(true)} stats={stats} statsError={statsError} />
        </div>
      </ErrorBoundary>
    )
  }

  const projectReleases = projects.flatMap((p) => p.releases || [])
  return (
    <ErrorBoundary>
      <div className="wrap">
        <header>
          <b>ShipOps</b>
          <nav>
            {['dashboard', 'services', 'releases', 'deployments', 'incidents', 'audit'].map((v) => (
              <button key={v} className={view === v ? 'nav active' : 'nav'} onClick={() => { setView(v); if (v === 'audit') loadAudit() }}>
                {v[0].toUpperCase() + v.slice(1)}
              </button>
            ))}
          </nav>
          <span>{user.name} ({user.role}) <button className="ghost-btn small" onClick={signOut}>Sign out</button></span>
        </header>
        {error && <div className="fail-box">{error} <button onClick={() => setError('')}>Dismiss</button></div>}
        {view === 'dashboard' && (
          <Dashboard data={dashboard} refresh={loadAll} busy={busy} onCheckNow={checkNow} onToggleSim={toggleSim} />
        )}
        {view === 'services' && dashboard && (
          <ServicesView services={dashboard.services} onCheckNow={checkNow} onToggleSim={toggleSim} busy={busy} user={user} />
        )}
        {view === 'releases' && (
          <ReleasesView projects={projects} onDeploy={loadAll} user={user} busy={busy} onSync={syncReleases} syncBusy={busy} />
        )}
        {view === 'deployments' && (
          <div>
            <DeployTable deployments={deployments} onOpen={openDeployment} />
            <div style={{ marginTop: 16 }}>
              <button onClick={refreshDeploymentDetail} disabled={!selectedDep}>Refresh detail</button>
            </div>
            <div style={{ marginTop: 16 }}>
              <DeploymentDetail dep={selectedDep} releases={projectReleases} onRollback={async () => { await loadAll(); await refreshDeploymentDetail() }} user={user} />
            </div>
          </div>
        )}
        {view === 'incidents' && (
          <div>
            <h2>Incidents</h2>
            {incidents.length === 0
              ? <div className="panel"><p className="muted">No incidents recorded. Incidents open after 2 consecutive failed health checks and auto-resolve when the service recovers.</p></div>
              : <IncidentTable incidents={incidents} onResolve={resolveIncident} user={user} />}
          </div>
        )}
        {view === 'audit' && (
          <div>
            <h2>Audit log</h2>
            {audit.length === 0
              ? <div className="panel"><p className="muted">No audit entries yet. Deploys, rollbacks, config changes and incident resolutions are recorded here.</p></div>
              : (
                <table>
                  <thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Target</th><th>Detail</th></tr></thead>
                  <tbody>
                    {audit.map((a) => (
                      <tr key={a.id}><td>{fmtTime(a.created_at)}</td><td>{a.actor_email || '—'}</td><td>{a.action}</td><td>{a.target}</td><td className="muted">{a.detail || ''}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
          </div>
        )}
      </div>
    </ErrorBoundary>
  )
}
