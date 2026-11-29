import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Activity, AudioLines, CircleAlert, FlaskConical, Info, LayoutDashboard, LoaderCircle, Menu, RefreshCw, ShieldCheck, WifiOff, X } from 'lucide-react'
import { api, type Analysis, type Dashboard as DashboardData, type Event, type IncidentRecord, type Scenario, type ScenarioId } from './api'
import { Events, Incidents } from './Collections'
import { Empty, IncidentDetail } from './components'
import { Simulator } from './Simulator'
import About from './About'
import { connectToApi } from './connection'

const Dashboard = lazy(() => import('./Dashboard'))
const pages = {
  visao: { label: 'Visão geral', icon: LayoutDashboard, summary: 'Acompanhe sinais operacionais e incidentes em um só lugar.' },
  incidentes: { label: 'Central de incidentes', icon: CircleAlert, summary: 'Investigue correlações, evidências e ações preventivas.' },
  eventos: { label: 'Central de eventos', icon: Activity, summary: 'Consulte os sinais simulados e suas métricas de referência.' },
  simulador: { label: 'Simulador', icon: FlaskConical, summary: 'Execute cenários fictícios e acompanhe o resultado da análise.' },
  sobre: { label: 'Sobre o YouPulse', icon: Info, summary: 'Conheça a proposta e os limites do protótipo.' },
}
type Page = keyof typeof pages
type Snapshot = { dashboard: DashboardData; events: Event[]; incidents: IncidentRecord[]; catalog: Scenario[]; dates: Map<string, string>; latest: Analysis | null; resetEnabled: boolean }

function route() {
  const [page, id, analysisId] = location.hash.slice(1).split('/')
  return { page: (Object.hasOwn(pages, page) ? page : 'visao') as Page, id, analysisId }
}

function loadSnapshot(signal: AbortSignal): Promise<Snapshot> {
  return Promise.all([
    api.dashboard(signal), api.events(signal), api.incidents(signal), api.scenarios(signal), api.history(signal), api.project(signal),
  ]).then(async ([dashboard, events, incidents, catalog, history, project]) => ({
    dashboard, events, incidents, catalog,
    resetEnabled: project.reset_enabled === true,
    dates: new Map(history.map(item => [item.id, item.created_at])),
    latest: dashboard.latest_analysis ? await api.analysis(dashboard.latest_analysis.id, signal) : null,
  }))
}

function Loading() {
  return <div className="panel loading" role="status"><LoaderCircle size={22} className="animate-spin" /> Carregando dados…</div>
}

function ConnectionPanel({ failed, retry }: { failed: boolean; retry: () => void }) {
  return <section className="connection-panel" aria-labelledby="connection-title">
    <div className={`connection-symbol${failed ? '' : ' pulsing'}`} aria-hidden="true">
      {failed ? <WifiOff size={30} /> : <Activity size={30} />}
    </div>
    <div role={failed ? 'alert' : 'status'}>
      <h2 id="connection-title">{failed ? 'Não foi possível conectar ao YouPulse' : 'Inicializando a inteligência operacional...'}</h2>
      <p>{failed ? 'A API continua indisponível. Verifique sua conexão e tente novamente.' : 'O servidor está sendo ativado. No primeiro acesso, esse processo pode levar alguns minutos.'}</p>
    </div>
    {failed ? <button className="button primary" onClick={retry}><RefreshCw size={16} aria-hidden="true" /> Tentar novamente</button>
      : <LoaderCircle className="connection-spinner" size={22} aria-hidden="true" />}
  </section>
}

function IncidentRoute({ id, dates }: { id: string; dates: Map<string, string> }) {
  const [item, setItem] = useState<IncidentRecord | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    api.incident(id, controller.signal).then(setItem).catch((failure: unknown) => {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Falha ao consultar o incidente.')
    })
    return () => controller.abort()
  }, [id])
  return <div className="stack"><a className="text-link" href="#incidentes">Todos os incidentes</a>
    {error ? <div className="notice error" role="alert">{error}</div> : item ? <IncidentDetail incident={item} analysisId={item.analysis_id} createdAt={dates.get(item.analysis_id)} /> : <Loading />}
  </div>
}

function HistoricalEvent({ id, analysisId }: { id: string; analysisId: string }) {
  const [events, setEvents] = useState<Event[] | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    api.analysis(analysisId, controller.signal).then(data => setEvents(data.events)).catch(() => {
      if (!controller.signal.aborted) setFailed(true)
    })
    return () => controller.abort()
  }, [analysisId])
  if (failed) return <div className="notice error" role="alert">Não foi possível consultar a execução original.</div>
  return events ? <Events events={events} eventId={id} /> : <Loading />
}

export default function App() {
  const [locationState, setLocationState] = useState(route)
  const [mobile, setMobile] = useState(false)
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [network, setNetwork] = useState<'loading' | 'ready' | 'offline'>('loading')
  const [connection, setConnection] = useState<'checking' | 'starting' | 'connected' | 'failed'>('checking')
  const [busy, setBusy] = useState<string | null>(null)
  const pendingAction = useRef(false)
  const [result, setResult] = useState<Analysis | null>(null)
  const [feedback, setFeedback] = useState<{ text: string; error?: boolean } | null>(null)
  const [revision, setRevision] = useState(0)
  const title = useRef<HTMLHeadingElement>(null)
  const { page, id, analysisId } = locationState

  useEffect(() => {
    const change = () => {
      setLocationState(route())
      setMobile(false)
      window.scrollTo(0, 0)
      title.current?.focus({ preventScroll: true })
    }
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    async function load() {
      const connected = await connectToApi(signal, () => setConnection('starting'))
      signal.throwIfAborted()
      setConnection(connected ? 'connected' : 'failed')
      if (!connected) {
        setNetwork('offline')
        return
      }
      try {
        const data = await loadSnapshot(signal)
        signal.throwIfAborted()
        setSnapshot(data)
        setNetwork('ready')
      } catch {
        if (signal.aborted) return
        controller.abort()
        setNetwork('offline')
      }
    }
    void load().catch(() => {
      if (signal.aborted) return
      setConnection('failed')
      setNetwork('offline')
    })
    return () => controller.abort()
  }, [revision])

  function refresh() {
    setConnection('checking')
    setNetwork('loading')
    setRevision(value => value + 1)
  }

  async function perform(action: ScenarioId | 'reanalyze' | 'reset') {
    if (pendingAction.current || network !== 'ready') return
    pendingAction.current = true
    setBusy(action)
    setFeedback(null)
    try {
      if (action === 'reset') {
        await api.reset()
        setResult(null)
        setSnapshot(null)
        setFeedback({ text: 'Dados demonstrativos limpos.' })
      } else {
        const next = await (action === 'reanalyze' ? api.analyze() : api.run(action))
        setResult(next)
        setFeedback({ text: action === 'reanalyze' ? 'Último lote reanalisado.' : 'Simulação concluída.' })
      }
      refresh()
    } catch (failure) {
      setFeedback({ text: failure instanceof Error && !(failure instanceof TypeError) ? failure.message : 'Não foi possível concluir a operação. Verifique a conexão com a API.', error: true })
      refresh()
    } finally {
      pendingAction.current = false
      setBusy(null)
    }
  }

  const latest = snapshot?.latest
  const mode = latest?.analysis_method === 'híbrida' ? 'Última análise: híbrida'
    : latest?.incidents.some(item => item.ai_status === 'indisponível') ? 'Última análise: fallback'
    : latest ? 'Última análise: regras' : 'Motor de regras disponível'

  return <div className="app-shell">
    <a href="#conteudo" className="skip" onClick={event => { event.preventDefault(); title.current?.focus() }}>Ir ao conteúdo</a>
    {mobile && <button className="mobile-overlay" aria-label="Fechar menu" onClick={() => setMobile(false)} />}
    <aside id="navigation" className={`sidebar ${mobile ? 'open' : ''}`} onKeyDown={event => { if (event.key === 'Escape') setMobile(false) }}>
      <a href="#visao" className="brand" onClick={() => setMobile(false)}><img src="/pulse.svg" width="42" height="42" alt="" /><span><strong>You<span>Pulse</span></strong><small>Inteligência operacional</small></span></a>
      <div className="nav-label">Área de trabalho</div>
      <nav aria-label="Navegação principal">{Object.entries(pages).map(([key, { label, icon: Icon }]) =>
        <a key={key} href={`#${key}`} className={page === key ? 'selected' : ''} aria-current={page === key ? 'page' : undefined} onClick={() => setMobile(false)}><Icon size={19} />{label}</a>,
      )}</nav>
      <div className="sidebar-footer"><div className="workspace-icon"><AudioLines size={19} /></div><div><strong>Ambiente local</strong><small>Protótipo independente</small></div></div>
    </aside>
    <div className="workspace">
      <header className="topbar">
        <div className="topbar-label"><button className="icon-button menu-toggle" aria-label={mobile ? 'Fechar menu' : 'Abrir menu'} aria-controls="navigation" aria-expanded={mobile} onClick={() => setMobile(value => !value)}>{mobile ? <X size={21} /> : <Menu size={21} />}</button><span>Monitoramento operacional</span><img className="mobile-brand" src="/pulse.svg" width="30" height="30" alt="YouPulse" /></div>
        <div className="topbar-status"><span className={`pill connectivity ${connection === 'connected' ? 'ready' : connection === 'failed' ? 'offline' : 'loading'}`} role="status"><i />{{ connected: 'API conectada', failed: 'API indisponível', starting: 'Servidor inicializando', checking: 'Conectando à API' }[connection]}</span><span className="pill demo"><FlaskConical size={14} /> Demonstração</span><span className="pill mode"><ShieldCheck size={14} />{network === 'ready' ? mode : 'Modo a verificar'}</span></div>
      </header>
      <main id="conteudo" className="content">
        <div className="page-heading"><div><h1 ref={title} tabIndex={-1}>{pages[page].label}</h1><p>{pages[page].summary}</p></div>
          {(page === 'visao' || page === 'simulador') && <div className="page-actions"><button className="button secondary" onClick={refresh} disabled={network === 'loading' || !!busy}><RefreshCw size={16} /> Atualizar</button><button className="button primary" disabled={network !== 'ready' || !!busy || !snapshot?.dashboard.total_events} onClick={() => void perform('reanalyze')}><AudioLines size={16} />{busy === 'reanalyze' ? 'Analisando…' : 'Reanalisar lote'}</button></div>}
        </div>
        {(connection === 'starting' || connection === 'failed') && <ConnectionPanel failed={connection === 'failed'} retry={refresh} />}
        {network === 'offline' && connection === 'connected' && <div className="notice error" role="alert"><WifiOff size={19} /><div><strong>Não foi possível carregar os dados.</strong><p>Tente atualizar os dados da aplicação.</p></div><button className="button secondary" onClick={refresh}>Tentar novamente</button></div>}
        {feedback && <div className={`notice ${feedback.error ? 'error' : 'success'}`} role={feedback.error ? 'alert' : 'status'}><span>{feedback.text}</span><button className="icon-button" aria-label="Dispensar aviso" onClick={() => setFeedback(null)}><X size={16} /></button></div>}
        {page === 'sobre' ? <About /> : snapshot ? <>
          {page === 'visao' && <Suspense fallback={<Loading />}><Dashboard data={snapshot.dashboard} events={snapshot.events} incidents={snapshot.incidents} dates={snapshot.dates} /></Suspense>}
          {page === 'eventos' && (id && analysisId ? <HistoricalEvent key={`${id}/${analysisId}`} id={id} analysisId={analysisId} /> : <Events events={snapshot.events} eventId={id} />)}
          {page === 'incidentes' && (id ? <IncidentRoute key={id} id={id} dates={snapshot.dates} /> : <Incidents incidents={snapshot.incidents} dates={snapshot.dates} />)}
          {page === 'simulador' && <Simulator catalog={snapshot.catalog} result={result ?? snapshot.latest} busy={busy} online={network === 'ready'} resetEnabled={snapshot.resetEnabled} run={scenario => void perform(scenario)} reset={() => void perform('reset')} />}
        </> : connection === 'starting' || connection === 'failed' ? null : network === 'loading' ? <Loading /> : <section className="panel"><Empty title="Dados indisponíveis" /></section>}
      </main>
    </div>
  </div>
}
