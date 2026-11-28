import { Activity, ArrowUpRight, AudioLines, CircleAlert, Layers3, ListChecks, Play, Radio, TriangleAlert } from 'lucide-react'
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { metrics, type Dashboard as DashboardData, type Event, type IncidentRecord, type Severity } from './api'
import { Empty, PanelTitle } from './components'
import { IncidentTable } from './Collections'
import { areaName, number, scenarios, severityColors, severityLabels } from './presentation'

export default function Dashboard({ data, events, incidents, dates }: { data: DashboardData; events: Event[]; incidents: IncidentRecord[]; dates: Map<string, string> }) {
  const areas = new Set(incidents.flatMap(item => item.affected_areas))
  const severity = Object.entries(severityLabels).map(([key, label]) => ({
    label, value: data.incidents_by_severity[key as Severity], color: severityColors[key as Severity],
  }))
  const groups = new Map<string, number>()
  const timeline = new Map<number, number>()
  for (const event of events) {
    const area = metrics[event.metric][1]
    groups.set(area, (groups.get(area) ?? 0) + 1)
    const minute = Math.floor(Date.parse(event.observed_at) / 60000) * 60000
    timeline.set(minute, (timeline.get(minute) ?? 0) + 1)
  }
  const areaSeries = [...groups].sort((a, b) => b[1] - a[1])
  const minutes = [...timeline.keys()].sort((a, b) => a - b)
  const first = minutes[0] ?? 0
  const last = minutes.at(-1) ?? first
  const interval = Math.max(1, Math.ceil(((last - first) / 60000 + 1) / 36))
  const bucketSize = interval * 60000
  const history = Array.from({ length: Math.floor((last - first) / bucketSize) + 1 },
    (_, index) => ({ time: first + index * bucketSize, count: 0 }))
  for (const [time, count] of timeline) history[Math.floor((time - first) / bucketSize)].count += count
  const priorities = [...incidents].sort((a, b) => Object.keys(severityLabels).indexOf(a.severity) - Object.keys(severityLabels).indexOf(b.severity)).slice(0, 3)
  const cards = [
    { label: 'Eventos monitorados', value: data.total_events, icon: Activity, color: 'lime', note: 'Sinais registrados pela operação' },
    { label: 'Incidentes identificados', value: data.total_incidents, icon: CircleAlert, color: 'blue', note: 'Correlações com evidência suficiente' },
    { label: 'Incidentes críticos', value: data.incidents_by_severity['crítico'], icon: TriangleAlert, color: 'red', note: 'Ocorrências de maior gravidade' },
    { label: 'Áreas impactadas', value: areas.size, icon: Layers3, color: 'violet', note: 'Áreas vinculadas a incidentes' },
  ]
  return <div className="stack">
    <section className="hero">
      <svg className="hero-visual" aria-hidden="true" viewBox="0 0 610 230" preserveAspectRatio="xMidYMid slice">
        <defs><pattern id="hero-grid" width="27" height="27" patternUnits="userSpaceOnUse"><path d="M27 0H0V27" fill="none" stroke="#39532f" strokeOpacity=".45" /></pattern><linearGradient id="pulse-line"><stop stopColor="#6e9b35" stopOpacity="0"/><stop offset=".37" stopColor="#b0ef29"/><stop offset=".78" stopColor="#b0ef29"/><stop offset="1" stopColor="#b0ef29" stopOpacity="0"/></linearGradient><linearGradient id="grid-fade"><stop stopColor="white" stopOpacity="0"/><stop offset=".32" stopColor="white"/></linearGradient><mask id="grid-mask"><rect width="610" height="230" fill="url(#grid-fade)"/></mask></defs>
        <rect width="610" height="230" fill="url(#hero-grid)" mask="url(#grid-mask)"/>
        <path d="M0 139H157l14-12 12 12h35l13-27 19 58 28-89 23 58h22l17-14 16 14h37l18-37 19 64 19-27H610" fill="none" stroke="url(#pulse-line)" strokeWidth="2" strokeLinejoin="round"/>
        <circle cx="278" cy="81" r="5" fill="#b0ef29"/><circle cx="278" cy="81" r="11" fill="none" stroke="#b0ef29" opacity=".38"/><circle cx="411" cy="102" r="4" fill="#b0ef29"/><circle cx="411" cy="102" r="9" fill="none" stroke="#b0ef29" opacity=".28"/>
      </svg>
      <div className="hero-copy"><span className="hero-label"><Radio size={15} /> Inteligência preventiva</span><h2>Inteligência que conecta sinais<br className="hero-break" /> antes que se tornem crises.</h2>
        <p>Monitore eventos, investigue incidentes e visualize como sinais de diferentes áreas se relacionam.</p>
        <a className="button primary" href="#simulador"><Play size={16} /> Abrir simulador</a></div>
    </section>
    <div className="stats">{cards.map(({ label, value, icon: Icon, color, note }) => <section className="stat panel" key={label}>
      <div className="stat-top"><span>{label}</span><span className={`icon-square ${color}`}><Icon size={18} /></span></div><strong>{number(value)}</strong><p>{note}</p>
    </section>)}</div>
    <div className="chart-grid">
      <section className="panel">
        <PanelTitle title="Evolução de eventos" subtitle={interval === 1 ? 'Registros por minuto de observação' : `Registros por intervalo de ${interval} minutos`} action={<AudioLines className="panel-icon" size={19} />} />
        <div className="chart-body">
          {history.length >= 2 ? <ResponsiveContainer width="100%" height="100%"><AreaChart data={history} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
            <defs><linearGradient id="event-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#b0ef29" stopOpacity={0.3}/><stop offset="100%" stopColor="#b0ef29" stopOpacity={0.01}/></linearGradient></defs>
            <CartesianGrid stroke="#2b4058" vertical={false} strokeDasharray="4 4"/><XAxis dataKey="time" type="number" domain={['dataMin', 'dataMax']} tickFormatter={time => new Date(time).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })} minTickGap={28} tick={{ fill: '#a4b2c2', fontSize: 12 }} axisLine={false} tickLine={false}/>
            <YAxis allowDecimals={false} width={34} tick={{ fill: '#a4b2c2', fontSize: 12 }} tickLine={false} axisLine={false}/>
            <Tooltip contentStyle={tooltipStyle} labelFormatter={time => new Date(Number(time)).toLocaleString('pt-BR')} />
            <Area name="Eventos" dataKey="count" type="stepAfter" stroke="#b0ef29" fill="url(#event-fill)" strokeWidth={2} isAnimationActive={false}/>
          </AreaChart></ResponsiveContainer> : <div className="chart-placeholder"><Empty title="Sem dados para a série temporal"><p>Os eventos aparecerão após uma simulação.</p></Empty></div>}
        </div>
      </section>
      <section className="panel"><PanelTitle title="Incidentes por gravidade" subtitle="Distribuição dos registros identificados" />
        <div className="severity-chart">
          <div className="donut">
            {!!data.total_incidents && <ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={severity.filter(item => item.value > 0)} dataKey="value" nameKey="label" innerRadius="71%" outerRadius="91%" stroke="none" isAnimationActive={false}>{severity.filter(item => item.value > 0).map(item => <Cell key={item.label} fill={item.color}/>)}</Pie><Tooltip contentStyle={tooltipStyle} /></PieChart></ResponsiveContainer>}
            <div className="donut-label"><strong>{number(data.total_incidents)}</strong><span>Total</span></div>
          </div>
          <ul className="legend">{severity.map(item => <li key={item.label}><i style={{ background: item.color }} /><span>{item.label}</span><strong>{number(item.value)}</strong></li>)}</ul>
        </div>
        {!data.total_incidents && <p className="chart-note">Nenhum incidente registrado.</p>}
      </section>
    </div>
    <div className="chart-grid">
      <section className="panel"><PanelTitle title="Incidentes recentes" subtitle="Últimas ocorrências registradas" action={<a className="text-link shrink-0" href="#incidentes">Ver todos <ArrowUpRight size={14} /></a>} />
        {incidents.length ? <IncidentTable incidents={incidents.slice(0, 5)} dates={dates} compact /> : <Empty title="Nenhum incidente registrado" />}
      </section>
      <section className="panel"><PanelTitle title="Eventos por área" subtitle="Volume de sinais por origem operacional" />
        {areaSeries.length ? <ul className="area-bars">{areaSeries.map(([area, count]) => <li key={area}><span>{areaName(area)}</span><strong>{number(count)}</strong><meter min={0} max={areaSeries[0][1]} value={count} aria-label={areaName(area)} /></li>)}</ul> : <Empty title="Nenhum evento registrado" />}
      </section>
    </div>
    <section className="panel"><PanelTitle title="Recomendações prioritárias" subtitle="Ações sugeridas para os incidentes de maior gravidade" action={<ListChecks size={19} className="panel-icon" />} />
      {priorities.length ? <ul className="recommendations">{priorities.map(item => <li key={item.id}><a href={`#incidentes/${item.id}`}>{scenarios[item.kind].title}</a><p>{item.preventive_actions[0]}</p></li>)}</ul> : <Empty title="Nenhuma recomendação disponível" />}
    </section>
  </div>
}

const tooltipStyle = { background: '#14263d', border: '1px solid #2b4058', borderRadius: 10, color: '#f8fafc' }
