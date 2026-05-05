import { useEffect, useState } from 'react'
import {
  Activity,
  BarChart3,
  Brain,
  ChevronDown,
  Download,
  HeartPulse,
  Info,
  LayoutDashboard,
  LogOut,
  Plus,
  Search,
  ShieldCheck,
  Star,
  Stethoscope,
  Target,
  Users,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import './App.css'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

// ── Shared types ────────────────────────────────────────────────────────────
type ApiList<T> = { items: T[]; total: number }
type User       = { id: string; name: string; email: string; role: string }

type PlanType   = { id: string; name: string; part: string }
type Contract   = { id: string; name: string; contract_id: string; plan_type_id: string }
type Domain     = { id: string; name: string; weight: number }
type MeasureRef = { id: string; measure_id: string; name: string; domain_id: string; data_source: string }

type Reference  = {
  contracts:  Contract[]
  plan_types: PlanType[]
  domains:    Domain[]
  measures:   MeasureRef[]
}

type Measure = {
  id: string
  contract_id: string
  plan_type_id: string
  measure_id: string
  name: string
  domain: string
  domain_id: string
  weight: number
  denominator: number
  data_source: string
  current_rate: number
  eoy_rate: number
  star_rating: number
  predicted_star_rating: number
  gap_count: number
  gap_to_next_star: number
  required_closures: number
  is_hedis: boolean
  is_display: boolean
  is_inverse: boolean
  thresholds?: Record<string, number>
}
type MeasureSummary = Measure & {
  contracts_covered: number
}
type Provider = {
  id: string; name: string; specialty: string; group_name: string
  geography: string; closure_rate: number; attributed_members: number
  open_gaps: number; ranking_score: number
}
type Member = {
  id: string; name: string; age: number; gender: string; geography: string
  risk_score: number; compliance_probability: number; open_gaps: number; priority_score: number
}
type Dashboard = {
  current_star: number; predicted_star: number; delta: number
  mapped_population: number
  total_gaps: number; open_gaps: number
  contracts: Contract[]; plan_types: PlanType[]
  domains: { domain: string; domain_id: string; current_star: number; predicted_star: number; gap_count: number; measures: number }[]
  impacting_measures: Measure[]; insights: string[]
  focus_measures: FocusMeasure[]; goals: Goal[]
}
type FocusMeasure = Measure & {
  impact_score: number
  closure_feasibility: number
  recommendation: string
  top_providers: { name: string; open_gaps: number }[]
  high_impact_members: number
  suggested_intervention: string
  expected_uplift: number
}
type Goal = {
  id: string; measure_id: string; contract_id: string
  measure_name: string; contract_name: string
  target_rate: number; target_star: number; status: string
  progress: number; current_rate: number; eoy_rate: number; summary: string
}

// ── Active filters shape passed to every page ────────────────────────────
type Filters = {
  contractId:  string
  planTypeId:  string
  domainId:    string
  measureId:   string
}

// ── API helpers ──────────────────────────────────────────────────────────
async function api<T>(path: string, token?: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  })
  if (!response.ok) throw new Error(await response.text())
  return response.json()
}

function exportResource(resource: string) {
  window.open(`${API_BASE}/api/export/${resource}.csv`, '_blank')
}
function formatPercent(value: number) {
  return `${Math.round(value * 1000) / 10}%`
}

function starFromRate(rate: number, isInverse: boolean, thresholds?: Record<string, number>) {
  const fallback = isInverse
    ? { 1: 99.0, 2: 82.0, 3: 75.0, 4: 65.0, 5: 58.0 }
    : { 1: 1.0, 2: 58.0, 3: 65.0, 4: 75.0, 5: 82.0 }
  const normalized = {
    1: Number(thresholds?.['1'] ?? fallback[1]),
    2: Number(thresholds?.['2'] ?? fallback[2]),
    3: Number(thresholds?.['3'] ?? fallback[3]),
    4: Number(thresholds?.['4'] ?? fallback[4]),
    5: Number(thresholds?.['5'] ?? fallback[5]),
  }
  for (const star of [5, 4, 3, 2, 1] as const) {
    if (isInverse ? rate <= normalized[star] : rate >= normalized[star]) return star
  }
  return 1
}

function buildQuery(filters: Partial<Filters> & Record<string, string | undefined>) {
  const params = new URLSearchParams()
  if (filters.contractId)  params.set('contract_id',  filters.contractId)
  if (filters.planTypeId)  params.set('plan_type_id', filters.planTypeId)
  if (filters.domainId)    params.set('domain_id',    filters.domainId)
  return params.toString() ? `?${params}` : ''
}

// ── Small components ─────────────────────────────────────────────────────
function StarBadge({ value }: { value: number }) {
  const tone = value >= 4 ? 'good' : value >= 3 ? 'warn' : 'risk'
  return <span className={`star-badge ${tone}`}>{value.toFixed(1)} ★</span>
}

function StatCard({ label, value, detail, icon }: { label: string; value: string; detail: string; icon: React.ReactNode }) {
  return (
    <section className="card stat-card">
      <div className="stat-icon">{icon}</div>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </section>
  )
}

function DataTable({ columns, rows }: { columns: string[]; rows: React.ReactNode[][] }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr>{columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>{rows.map((row, ri) => <tr key={ri}>{row.map((cell, ci) => <td key={ci}>{cell}</td>)}</tr>)}</tbody>
      </table>
    </div>
  )
}

// ── useApiData hook ──────────────────────────────────────────────────────
function useApiData<T>(path: string) {
  const [data, setData]       = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError]     = useState('')
  useEffect(() => {
    let alive = true
    setLoading(true)
    api<T>(path)
      .then((result) => { if (alive) { setData(result); setError('') } })
      .catch((err)   => { if (alive) setError(err.message) })
      .finally(()    => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [path])
  return { data, loading, error }
}

// ── Login ────────────────────────────────────────────────────────────────
function Login({ onLogin }: { onLogin: (token: string, user: User) => void }) {
  const [email,    setEmail]    = useState('admin@perform.local')
  const [password, setPassword] = useState('password')
  const [error,    setError]    = useState('')

  async function submit(event: React.FormEvent) {
    event.preventDefault(); setError('')
    const response = await fetch(`${API_BASE}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    })
    if (!response.ok) { setError('Invalid credentials. Try admin@perform.local / password.'); return }
    const data = await response.json()
    onLogin(data.access_token, data.user)
  }

  return (
    <main className="login-page">
      <section className="login-card">
        <div className="brand-mark"><Star size={30} /></div>
        <h1>PERFORM+ Star Analytics</h1>
        <p>CMS Star Ratings analytics — Phase 1 &amp; 2 prototype.</p>
        <form onSubmit={submit}>
          <label>Email<input value={email}    onChange={(e) => setEmail(e.target.value)} /></label>
          <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          {error && <div className="error">{error}</div>}
          <button type="submit">Sign in</button>
        </form>
        <small>Demo: admin / analyst / care / executive @perform.local — password: password</small>
      </section>
    </main>
  )
}

// ── Executive Summary ─────────────────────────────────────────────────────
function ExecutiveSummary({ d }: { d: Dashboard }) {
  const gapRate      = d.total_gaps > 0 ? Math.round((d.open_gaps / d.total_gaps) * 100) : 0
  const trendLabel   = d.delta > 0.05 ? 'improving' : d.delta < -0.05 ? 'declining' : 'stable'
  const topRisk      = d.impacting_measures[0]
  const topFocus     = d.focus_measures[0]
  const sortedDoms   = [...d.domains].sort((a, b) => a.current_star - b.current_star)
  const lowestDom    = sortedDoms[0]
  const highestDom   = sortedDoms[sortedDoms.length - 1]
  const atRiskCount  = d.impacting_measures.filter((m) => m.star_rating < 3).length
  const closureGap   = d.open_gaps > 0 && d.mapped_population > 0
    ? ((d.open_gaps / d.mapped_population) * 100).toFixed(1)
    : '0'

  const insights: { category: string; severity: 'good' | 'warn' | 'risk'; icon: string; text: string }[] = [
    {
      category: 'Overall Performance',
      severity: d.delta >= 0 ? (d.current_star >= 4 ? 'good' : 'warn') : 'risk',
      icon: '★',
      text: `Star rating stands at ${d.current_star.toFixed(1)} across the mapped population, with EOY projected at ${d.predicted_star.toFixed(1)} — a ${d.delta >= 0 ? '+' : ''}${d.delta.toFixed(1)} star movement. Performance trend is ${trendLabel}.`,
    },
    {
      category: 'Gap Closure',
      severity: gapRate > 60 ? 'risk' : gapRate > 35 ? 'warn' : 'good',
      icon: '⚡',
      text: `${d.open_gaps.toLocaleString()} open gaps remain across ${d.mapped_population.toLocaleString()} mapped members — ${closureGap} gaps per member on average. ${gapRate}% of total tracked gaps are still open, indicating ${gapRate > 60 ? 'urgent' : gapRate > 35 ? 'moderate' : 'manageable'} closure pressure.`,
    },
    ...(topRisk ? [{
      category: 'Top At-Risk Measure',
      severity: 'risk' as const,
      icon: '⚠',
      text: `${topRisk.name} (${topRisk.measure_id}) carries the largest threshold gap at ${formatPercent(topRisk.gap_to_next_star)} with ${topRisk.gap_count.toLocaleString()} open gaps. ${atRiskCount > 1 ? `${atRiskCount} measures are currently below 3 stars.` : 'Immediate focus here can prevent further star erosion.'}`,
    }] : []),
    ...(lowestDom && highestDom && lowestDom.domain !== highestDom.domain ? [{
      category: 'Domain Disparity',
      severity: (lowestDom.current_star < 3 ? 'risk' : 'warn') as 'risk' | 'warn',
      icon: '◎',
      text: `${lowestDom.domain} is the lowest-performing domain at ${lowestDom.current_star.toFixed(1)} stars (${lowestDom.measures} measures), while ${highestDom.domain} leads at ${highestDom.current_star.toFixed(1)} stars. Targeted domain-level interventions can narrow this gap.`,
    }] : []),
    ...(topFocus ? [{
      category: 'Priority Recommendation',
      severity: 'good' as const,
      icon: '→',
      text: `${topFocus.name} offers the highest impact opportunity (score ${topFocus.impact_score.toFixed(1)}) with ${formatPercent(topFocus.closure_feasibility)} closure feasibility. Closing ~${topFocus.required_closures.toLocaleString()} gaps here delivers the best return on intervention effort.`,
    }] : []),
  ]

  return (
    <section className="card exec-summary">
      <div className="section-title">
        <div>
          <h2>Executive Summary</h2>
          <span>AI-generated analysis · updates with filter scope</span>
        </div>
        <span className="exec-badge">AI</span>
      </div>
      <div className="exec-insights">
        {insights.map((item, i) => (
          <div className={`exec-row exec-${item.severity}`} key={i}>
            <div className="exec-row-left">
              <span className="exec-icon">{item.icon}</span>
              <span className="exec-category">{item.category}</span>
            </div>
            <p className="exec-text">{item.text}</p>
          </div>
        ))}
      </div>
    </section>
  )
}

// ── Dashboard page ────────────────────────────────────────────────────────
function DashboardPage({ filters }: { filters: Filters }) {
  const [showImpactInfo, setShowImpactInfo] = useState(false)
  const q        = buildQuery(filters)
  const overview = useApiData<Dashboard>(`/api/dashboard/overview${q}`)
  const trends   = useApiData<{ year: string; star: number }[]>(`/api/dashboard/trends${q}`)
  const starDist = useApiData<{ star: number; count: number }[]>(`/api/dashboard/star-distribution${q}`)

  if (overview.loading || !overview.data) return <div className="card">Loading dashboard…</div>
  if (overview.error) return <div className="error">{overview.error}</div>

  const d = overview.data
  const domainBars = d.domains.map((dm) => ({
    name: dm.domain,
    current: dm.current_star,
    predicted: dm.predicted_star,
  }))
  const starBarData = (starDist.data ?? []).map(({ star, count }) => ({
    label: `${star} ★`,
    count,
  }))
  return (
    <div className="dash-layout">
      {/* ── KPI ribbon ──────────────────────────────────────── */}
      <div className="kpi-ribbon">
        <div className="kpi-card accent">
          <div className="kpi-icon"><Star size={20} /></div>
          <div className="kpi-body">
            <span className="kpi-label">Overall Star Rating</span>
            <strong className="kpi-value">{d.current_star.toFixed(1)}</strong>
            <span className="kpi-sub">Weighted across contracts</span>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon emerald"><Brain size={20} /></div>
          <div className="kpi-body">
            <span className="kpi-label">Predicted EOY</span>
            <strong className="kpi-value">{d.predicted_star.toFixed(1)}</strong>
            <span className={`kpi-delta ${d.delta >= 0 ? 'up' : 'down'}`}>{d.delta >= 0 ? '▲' : '▼'} {Math.abs(d.delta).toFixed(1)} star</span>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon"><Users size={20} /></div>
          <div className="kpi-body">
            <span className="kpi-label">Mapped Population</span>
            <strong className="kpi-value">{d.mapped_population.toLocaleString()}</strong>
            <span className="kpi-sub">Members in current filter scope</span>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon amber"><Activity size={20} /></div>
          <div className="kpi-body">
            <span className="kpi-label">Open Gaps</span>
            <strong className="kpi-value">{d.open_gaps.toLocaleString()}</strong>
            <span className="kpi-sub">{d.total_gaps.toLocaleString()} total tracked</span>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon rose"><ShieldCheck size={20} /></div>
          <div className="kpi-body">
            <span className="kpi-label">At-Risk Measures</span>
            <strong className="kpi-value">{d.impacting_measures.length}</strong>
            <span className="kpi-sub">Driving next threshold</span>
          </div>
        </div>
      </div>

      {/* ── Executive Summary ───────────────────────────────── */}
      <ExecutiveSummary d={d} />

      {/* ── Row 2: trend + domain + star distribution (3-col) ── */}
      <div className="dash-row-3">
        <section className="card">
          <div className="section-title"><h2>Star Rating Trend</h2><span>Historical &rarr; EOY prediction</span></div>
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={trends.data ?? []}>
              <CartesianGrid stroke="#e2e8f0" strokeDasharray="4 4" />
              <XAxis dataKey="year" tick={{ fill: '#64748b', fontSize: 13 }} />
              <YAxis domain={[1, 5]} tick={{ fill: '#64748b', fontSize: 13 }} />
              <Tooltip contentStyle={{ borderRadius: 12, border: '1px solid #e2e8f0' }} />
              <Line type="monotone" dataKey="star" stroke="#2563eb" strokeWidth={3} dot={{ r: 5, fill: '#2563eb' }} activeDot={{ r: 7 }} />
            </LineChart>
          </ResponsiveContainer>
        </section>

        <section className="card">
          <div className="section-title"><h2>Domain Performance</h2><span>Current vs predicted</span></div>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={domainBars} barGap={4}>
              <CartesianGrid stroke="#e2e8f0" strokeDasharray="4 4" />
              <XAxis dataKey="name" tick={{ fill: '#64748b', fontSize: 11 }} interval={0} angle={-20} textAnchor="end" height={55} />
              <YAxis domain={[0, 5]} tick={{ fill: '#64748b', fontSize: 13 }} />
              <Tooltip contentStyle={{ borderRadius: 12, border: '1px solid #e2e8f0' }} />
              <Bar dataKey="current" name="Current" fill="#2563eb" radius={[6, 6, 0, 0]} />
              <Bar dataKey="predicted" name="Predicted EOY" fill="#93c5fd" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </section>

        <section className="card">
          <div className="section-title"><h2>Measures by Star Rating</h2><span>Horizontal bars by measure count</span></div>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={starBarData} layout="vertical" margin={{ top: 8, right: 12, bottom: 8, left: 8 }}>
              <CartesianGrid stroke="#e2e8f0" strokeDasharray="4 4" horizontal={false} />
              <XAxis type="number" allowDecimals={false} tick={{ fill: '#64748b', fontSize: 13 }} />
              <YAxis type="category" dataKey="label" width={38} tick={{ fill: '#64748b', fontSize: 13 }} />
              <Tooltip
                contentStyle={{ borderRadius: 12, border: '1px solid #e2e8f0' }}
                formatter={(value: number) => [`${value} measures`, 'Count']}
              />
              <Bar dataKey="count" name="Measures" fill="#60a5fa" radius={[0, 8, 8, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </section>
      </div>

      {/* ── Unified Focus Measure Recommendations ────────────── */}
      <section className="card">
        <div className="section-title">
          <div>
            <h2>Focus Measure Recommendations</h2>
            <span>Top 5 measures by impact score · AI-driven prioritisation</span>
          </div>
        </div>
        <div className="table-wrap focus-reco-table">
          <table>
            <thead>
              <tr>
                <th>Measure</th>
                <th>Current Star</th>
                <th>Gaps to Next Star</th>
                <th>Total Open Gaps</th>
                <th>Recommendation & Actions</th>
                <th>Expected Uplift</th>
                <th>Feasibility</th>
                <th className="impact-header-cell">
                  <span className="impact-header-inline">
                    Impact
                    <button
                      type="button"
                      className="impact-info-btn"
                      onClick={() => setShowImpactInfo((v) => !v)}
                      aria-label="Show impact score explanation"
                    >
                      <Info size={13} />
                    </button>
                  </span>
                  {showImpactInfo && (
                    <div className="impact-info-popover">
                      Impact score ranks measures by expected improvement potential.
                      It combines gap to next star, measure weight, closure feasibility,
                      and total open gaps. Higher score means higher priority.
                    </div>
                  )}
                </th>
              </tr>
            </thead>
            <tbody>
              {d.focus_measures.map((item, idx) => (
                <tr key={`${item.contract_id}-${item.id}`}>
                  <td>
                    <strong>{idx + 1}. {item.measure_id}</strong> — {item.name}
                  </td>
                  <td><StarBadge value={item.star_rating} /></td>
                  <td>{item.required_closures.toLocaleString()}</td>
                  <td>{item.gap_count.toLocaleString()}</td>
                  <td className="focus-actions-cell">
                    <p>{item.recommendation.replace(/^Prioritize[^:]*:\s*/i, '')}</p>
                    <div className="focus-actions">
                      <span className="focus-actions-title">Recommended Actions:</span>
                      <ul>
                        {item.top_providers.length > 0 && (
                          <li>
                            Target {item.top_providers.length} provider group{item.top_providers.length > 1 ? 's' : ''}: {item.top_providers.map((p) => `${p.name} (${p.open_gaps} gaps)`).join(', ')}
                          </li>
                        )}
                        <li>Focus on {item.high_impact_members.toLocaleString()} high-impact members</li>
                        <li>Suggested intervention: {item.suggested_intervention}</li>
                      </ul>
                    </div>
                  </td>
                  <td>
                    <span className="focus-uplift-chip">+{item.expected_uplift.toFixed(1)} stars</span>
                  </td>
                  <td><span className="focus-pill feasibility">{formatPercent(item.closure_feasibility)}</span></td>
                  <td><span className="focus-pill impact">{item.impact_score.toFixed(1)}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

// ── Measures page ─────────────────────────────────────────────────────────
function MeasuresPage({ filters }: { filters: Filters }) {
  const [classification, setClassification] = useState('')
  const [search, setSearch]                 = useState('')
  const [starRange, setStarRange]           = useState('')
  const [selected, setSelected]             = useState<Measure | null>(null)

  const params = new URLSearchParams()
  if (filters.contractId) params.set('contract_id',  filters.contractId)
  if (filters.planTypeId) params.set('plan_type_id', filters.planTypeId)
  if (filters.domainId)   params.set('domain_id',    filters.domainId)
  if (filters.measureId)  params.set('search',       filters.measureId)
  if (classification)     params.set('classification', classification)
  if (search)             params.set('search',         search)
  if (starRange)          params.set('star_range',      starRange)

  const focusParams = new URLSearchParams()
  if (filters.contractId) focusParams.set('contract_id',  filters.contractId)
  if (filters.planTypeId) focusParams.set('plan_type_id', filters.planTypeId)

  const measures = useApiData<ApiList<Measure>>(`/api/measures?${params}`)
  const focus    = useApiData<ApiList<FocusMeasure>>(`/api/measures/focus-recommendations?${focusParams}`)
  const items    = measures.data?.items ?? []
  const focusIds = new Set((focus.data?.items ?? []).map((item) => `${item.contract_id}-${item.id}`))
  const groupedByMeasure = new Map<string, Measure[]>()
  for (const item of items) {
    const bucket = groupedByMeasure.get(item.id)
    if (bucket) bucket.push(item)
    else groupedByMeasure.set(item.id, [item])
  }
  const measureSummaries: MeasureSummary[] = Array.from(groupedByMeasure.values()).map((group) => {
    const first = group[0]
    const contractsCovered = group.length
    const avgCurrentRate = group.reduce((sum, item) => sum + item.current_rate, 0) / contractsCovered
    const avgEoyRate = group.reduce((sum, item) => sum + item.eoy_rate, 0) / contractsCovered
    const derivedCurrentStar = starFromRate(avgCurrentRate, first.is_inverse, first.thresholds)
    const avgGapToNext = group.reduce((sum, item) => sum + item.gap_to_next_star, 0) / contractsCovered
    const totalGapCount = group.reduce((sum, item) => sum + item.gap_count, 0)
    const totalClosures = group.reduce((sum, item) => sum + item.required_closures, 0)
    const totalDenominator = group.reduce((sum, item) => sum + item.denominator, 0)
    const derivedPredictedStar = starFromRate(avgEoyRate, first.is_inverse, first.thresholds)

    return {
      ...first,
      current_rate: avgCurrentRate,
      eoy_rate: avgEoyRate,
      star_rating: derivedCurrentStar,
      predicted_star_rating: derivedPredictedStar,
      gap_count: totalGapCount,
      gap_to_next_star: avgGapToNext,
      required_closures: totalClosures,
      denominator: totalDenominator,
      contracts_covered: contractsCovered,
    }
  })
  const summaryById = new Map(measureSummaries.map((item) => [item.id, item]))
  const displayItems: MeasureSummary[] = filters.contractId
    ? items.map((item) => ({ ...item, contracts_covered: 1 }))
    : measureSummaries
  const hasFocusRecommendation = (item: MeasureSummary) => {
    if (filters.contractId) return focusIds.has(`${item.contract_id}-${item.id}`)
    return (focus.data?.items ?? []).some((focusItem) => focusItem.id === item.id)
  }

  return (
    <section className="card table-card">
      <div className="section-title">
        <div>
          <h2>Measure Analytics</h2>
          <span>
            Rates, predicted EOY, thresholds, and gap counts
            {!filters.contractId ? ` · ${displayItems.length} unique measures` : ''}
          </span>
          <span>
            Star bands: &lt;58 (1★), 58–&lt;65 (2★), 65–&lt;75 (3★), 75–82 (4★), &gt;82 (5★)
          </span>
        </div>
        <button className="ghost" onClick={() => exportResource('measures')}><Download size={16} />Export CSV</button>
      </div>
      <div className="toolbar">
        <label><Search size={16} /><input placeholder="Search measures" value={search} onChange={(e) => setSearch(e.target.value)} /></label>
        <select value={classification} onChange={(e) => setClassification(e.target.value)}>
          <option value="">All classifications</option>
          <option value="hedis">HEDIS</option>
          <option value="non-hedis">Non-HEDIS</option>
          <option value="display">Display</option>
          <option value="inverse">Inverse</option>
        </select>
        <select value={starRange} onChange={(e) => setStarRange(e.target.value)}>
          <option value="">Any star range</option>
          <option value="1-2">1–2 stars</option>
          <option value="3-3">3 stars</option>
          <option value="4-5">4–5 stars</option>
        </select>
      </div>
      <DataTable
        columns={['Measure', 'Weight', 'Current Star', 'Current Score', 'Predicted Star', 'Predicted Score', 'Denominator', 'Gaps', 'Closures to Next Star']}
        rows={displayItems.map((item) => [
          <button className="link-button" onClick={() => setSelected(item)}>
            {item.measure_id} — {item.name}
            {hasFocusRecommendation(item) ? <span className="ai-badge">AI Rec</span> : null}
          </button>,
          item.weight.toFixed(1),
          <StarBadge value={item.star_rating} />,
          item.current_rate.toFixed(1),
          <StarBadge value={item.predicted_star_rating} />,
          item.eoy_rate.toFixed(1),
          item.denominator.toLocaleString(),
          item.gap_count.toLocaleString(),
          item.required_closures.toLocaleString(),
        ])}
      />
      {selected && (
        <aside className="drawer">
          <button className="drawer-close" onClick={() => setSelected(null)}>Close</button>
          <h2>{selected.name}</h2>
          <p>{selected.measure_id} | {selected.data_source} | {selected.is_inverse ? 'Inverse' : 'Normal'}</p>
          {!filters.contractId && (
            <p>
              Aggregated across {(summaryById.get(selected.id)?.contracts_covered ?? 1).toLocaleString()} contracts.
            </p>
          )}
          <div className="drawer-stats">
            <StatCard label="Current Score" value={selected.current_rate.toFixed(1)} detail="Current numerator / denominator" icon={<Activity />} />
            <StatCard label="Predicted Score" value={selected.eoy_rate.toFixed(1)} detail="Basic prediction model" icon={<Brain />} />
            <StatCard label="Gap Count"    value={selected.gap_count.toLocaleString()}  detail="Open gap tracking"               icon={<Users />} />
          </div>
        </aside>
      )}
    </section>
  )
}

// ── Providers page ────────────────────────────────────────────────────────
function ProvidersPage() {
  const [specialty, setSpecialty] = useState('')
  const [geography, setGeography] = useState('')
  const params = new URLSearchParams()
  if (specialty) params.set('specialty', specialty)
  if (geography) params.set('geography', geography)
  const providers = useApiData<ApiList<Provider>>(`/api/providers?${params}`)
  const items = providers.data?.items ?? []

  return (
    <section className="card table-card">
      <div className="section-title">
        <div><h2>Provider Intelligence</h2><span>Ranked by closure performance, impact, and open gaps</span></div>
        <button className="ghost" onClick={() => exportResource('providers')}><Download size={16} />Export CSV</button>
      </div>
      <div className="toolbar">
        <select value={specialty} onChange={(e) => setSpecialty(e.target.value)}>
          <option value="">All specialties</option>
          <option value="Primary Care">Primary Care</option>
          <option value="Cardiology">Cardiology</option>
          <option value="Endocrinology">Endocrinology</option>
          <option value="Oncology">Oncology</option>
          <option value="Pharmacy">Pharmacy</option>
        </select>
        <select value={geography} onChange={(e) => setGeography(e.target.value)}>
          <option value="">All geographies</option>
          <option value="Northeast">Northeast</option>
          <option value="Midwest">Midwest</option>
          <option value="South">South</option>
          <option value="West">West</option>
        </select>
      </div>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={items.slice(0, 10)}>
          <XAxis dataKey="name" hide /><YAxis />
          <Tooltip />
          <Bar dataKey="ranking_score" fill="#0f766e">
            {items.slice(0, 10).map((item) => <Cell key={item.id} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      <DataTable
        columns={['Provider', 'Specialty', 'Group', 'Members', 'Open Gaps', 'Closure', 'Score']}
        rows={items.map((item) => [
          item.name, item.specialty, item.group_name,
          item.attributed_members.toLocaleString(),
          item.open_gaps.toLocaleString(),
          formatPercent(item.closure_rate),
          item.ranking_score.toFixed(1),
        ])}
      />
    </section>
  )
}

// ── Members page ──────────────────────────────────────────────────────────
function MembersPage({ filters }: { filters: Filters }) {
  const [riskTier, setRiskTier] = useState('')
  const params = new URLSearchParams()
  if (filters.contractId) params.set('contract_id', filters.contractId)
  if (riskTier)           params.set('risk_tier',   riskTier)
  const members = useApiData<ApiList<Member>>(`/api/members?${params}`)
  const items   = members.data?.items ?? []

  return (
    <section className="card table-card">
      <div className="section-title">
        <div><h2>Member Intelligence</h2><span>Prioritised by risk, compliance probability, and open gaps</span></div>
        <button className="ghost" onClick={() => exportResource('members')}><Download size={16} />Export CSV</button>
      </div>
      <div className="toolbar">
        <select value={riskTier} onChange={(e) => setRiskTier(e.target.value)}>
          <option value="">All risk tiers</option>
          <option value="high">High risk</option>
          <option value="medium">Medium risk</option>
          <option value="low">Low risk</option>
        </select>
      </div>
      <DataTable
        columns={['Member', 'Age', 'Gender', 'Geography', 'Risk', 'Compliance', 'Open Gaps', 'Priority']}
        rows={items.map((item) => [
          item.name, item.age, item.gender, item.geography,
          formatPercent(item.risk_score),
          formatPercent(item.compliance_probability),
          item.open_gaps,
          item.priority_score.toFixed(2),
        ])}
      />
    </section>
  )
}

// ── Goals page ────────────────────────────────────────────────────────────
function GoalsPage({ filters, token }: { filters: Filters; token: string }) {
  const [refresh,    setRefresh]    = useState(0)
  const [targetRate, setTargetRate] = useState('0.86')
  const [measureId,  setMeasureId]  = useState('')
  const [contractId, setContractId] = useState(filters.contractId)

  const goalParams = new URLSearchParams()
  if (filters.contractId) goalParams.set('contract_id', filters.contractId)
  goalParams.set('r', String(refresh))

  const measParams = new URLSearchParams()
  if (filters.contractId) measParams.set('contract_id', filters.contractId)
  if (filters.planTypeId) measParams.set('plan_type_id', filters.planTypeId)

  const goals     = useApiData<ApiList<Goal>>(`/api/goals?${goalParams}`)
  const measures  = useApiData<ApiList<Measure>>(`/api/measures?${measParams}`)
  const reference = useApiData<Reference>('/api/reference')

  async function createGoal(event: React.FormEvent) {
    event.preventDefault()
    const mId = measureId || measures.data?.items[0]?.id
    const cId = contractId || filters.contractId || reference.data?.contracts[0]?.id
    if (!mId || !cId) return
    await fetch(`${API_BASE}/api/goals`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ measure_id: mId, contract_id: cId, target_rate: Number(targetRate), target_star: 4 }),
    })
    setRefresh((v) => v + 1)
  }

  return (
    <section className="card table-card">
      <div className="section-title">
        <div><h2>Custom Goal Tracking</h2><span>Set goals and compare current trajectory to target</span></div>
        <button className="ghost" onClick={() => exportResource('goals')}><Download size={16} />Export CSV</button>
      </div>
      <form className="goal-form" onSubmit={createGoal}>
        <select value={measureId} onChange={(e) => setMeasureId(e.target.value)}>
          <option value="">Select measure</option>
          {(measures.data?.items ?? []).map((m) => <option key={m.id} value={m.id}>{m.measure_id} — {m.name}</option>)}
        </select>
        <select value={contractId || filters.contractId} onChange={(e) => setContractId(e.target.value)}>
          <option value="">Select contract</option>
          {(reference.data?.contracts ?? []).map((c) => <option key={c.id} value={c.id}>{c.contract_id} — {c.name}</option>)}
        </select>
        <input value={targetRate} onChange={(e) => setTargetRate(e.target.value)} placeholder="Target rate (0–1)" />
        <button type="submit"><Plus size={16} />Create Goal</button>
      </form>
      <DataTable
        columns={['Goal', 'Contract', 'Current', 'EOY', 'Target', 'Status', 'Progress']}
        rows={(goals.data?.items ?? []).map((goal) => [
          goal.measure_name,
          goal.contract_name,
          formatPercent(goal.current_rate),
          formatPercent(goal.eoy_rate),
          formatPercent(goal.target_rate),
          <span className={`status-chip ${goal.status}`}>{goal.status}</span>,
          <progress value={goal.progress} max="1" />,
        ])}
      />
    </section>
  )
}

// ── Shell (nav + 4-dropdown filter bar) ──────────────────────────────────
function Shell({ user, onLogout }: { user: User; onLogout: () => void }) {
  const [page, setPage] = useState('dashboard')

  const [selectedContract,  setSelectedContract]  = useState('')
  const [selectedPlanType,  setSelectedPlanType]  = useState('')

  const reference = useApiData<Reference>('/api/reference')
  const contracts  = reference.data?.contracts  ?? []
  const planTypes  = reference.data?.plan_types ?? []

  // Derive the effective plan type: explicit selection, or inferred from the selected contract
  const effectivePlanType = selectedPlanType
    || (selectedContract ? contracts.find((c) => c.id === selectedContract)?.plan_type_id ?? '' : '')

  // Show only contracts that match the explicitly selected plan type
  const visibleContracts = selectedPlanType
    ? contracts.filter((c) => c.plan_type_id === selectedPlanType)
    : contracts

  function handleContractChange(contractId: string) {
    setSelectedContract(contractId)
    if (contractId) {
      // Auto-select the matching plan type so both dropdowns stay in sync
      const contract = contracts.find((c) => c.id === contractId)
      if (contract) setSelectedPlanType(contract.plan_type_id)
    } else {
      // Cleared the contract — keep plan type as-is (user can clear separately)
    }
  }

  function handlePlanTypeChange(planTypeId: string) {
    setSelectedPlanType(planTypeId)
    if (!planTypeId) {
      // Cleared plan type → also clear contract since it was scoped
      setSelectedContract('')
    } else if (selectedContract) {
      // If the current contract doesn't belong to the new plan type, clear it
      const contract = contracts.find((c) => c.id === selectedContract)
      if (contract && contract.plan_type_id !== planTypeId) setSelectedContract('')
    }
  }

  const filters: Filters = {
    contractId:  selectedContract,
    planTypeId:  effectivePlanType,
    domainId:    '',
    measureId:   '',
  }

  const nav = [
    ['dashboard', 'Dashboard', <LayoutDashboard size={18} />],
    ['measures',  'Measures',  <BarChart3 size={18} />],
    ['providers', 'Providers', <Stethoscope size={18} />],
    ['members',   'Members',   <HeartPulse size={18} />],
    ['goals',     'Goals',     <Target size={18} />],
  ] as const

  return (
    <div className="app-shell">
      {/* ── Top nav ──────────────────────────────────────────── */}
      <header className="topnav">
        <div className="brand">
          <Star size={22} />
          <div><strong>PERFORM+</strong><span>Star Analytics</span></div>
        </div>
        <nav className="topnav-tabs">
          {nav.map(([id, label, icon]) => (
            <button key={id} className={page === id ? 'active' : ''} onClick={() => setPage(id)}>
              {icon}{label}
            </button>
          ))}
        </nav>
        <div className="topnav-actions">
          <div className="user-pill">{user.name}<span>{user.role}</span></div>
          <button className="logout-btn" onClick={onLogout}><LogOut size={16} /></button>
        </div>
      </header>

      {/* ── Filter bar (Contract + MA Plan) ─────────────────── */}
      <div className="filter-bar">
        <div className="filter-item">
          <label className="filter-label">Contract</label>
          <div className="filter-select-wrap">
            <select value={selectedContract} onChange={(e) => handleContractChange(e.target.value)}>
              <option value="">All Contracts</option>
              {visibleContracts.map((c) => (
                <option key={c.id} value={c.id}>{c.contract_id} — {c.name}</option>
              ))}
            </select>
            <ChevronDown size={14} className="select-chevron" />
          </div>
        </div>

        <div className="filter-item">
          <label className="filter-label">MA Plans</label>
          <div className="filter-select-wrap">
            <select value={selectedPlanType} onChange={(e) => handlePlanTypeChange(e.target.value)}>
              <option value="">All Plan Types</option>
              {planTypes.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
            <ChevronDown size={14} className="select-chevron" />
          </div>
        </div>

        {(selectedContract || selectedPlanType) && (
          <button
            className="filter-clear"
            onClick={() => { setSelectedContract(''); setSelectedPlanType('') }}
          >
            Clear filters
          </button>
        )}
      </div>

      {/* ── Page content ─────────────────────────────────────── */}
      <main>
        {page === 'dashboard' && <DashboardPage filters={filters} />}
        {page === 'measures'  && <MeasuresPage  filters={filters} />}
        {page === 'providers' && <ProvidersPage />}
        {page === 'members'   && <MembersPage   filters={filters} />}
        {page === 'goals'     && <GoalsPage      filters={filters} token={localStorage.getItem('psa-token') ?? ''} />}
      </main>
    </div>
  )
}

// ── Root ─────────────────────────────────────────────────────────────────
export default function App() {
  const [token, setToken] = useState(localStorage.getItem('psa-token') ?? '')
  const [user,  setUser]  = useState<User | null>(() => {
    const stored = localStorage.getItem('psa-user')
    return stored ? JSON.parse(stored) : null
  })

  function onLogin(nextToken: string, nextUser: User) {
    localStorage.setItem('psa-token', nextToken)
    localStorage.setItem('psa-user', JSON.stringify(nextUser))
    setToken(nextToken); setUser(nextUser)
  }
  function onLogout() {
    localStorage.removeItem('psa-token'); localStorage.removeItem('psa-user')
    setToken(''); setUser(null)
  }

  if (!token || !user) return <Login onLogin={onLogin} />
  return <Shell user={user} onLogout={onLogout} />
}
