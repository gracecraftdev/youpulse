import { useState } from 'react'
import { Search } from 'lucide-react'
import { metrics, type Event, type IncidentRecord, type Severity } from './api'
import { Badge, Empty } from './components'
import { areaName, formatDate, formatMetric, normalize, number, provenance, scenarios, severityLabels } from './presentation'

export function EventTable({ events, analysisId }: { events: Event[]; analysisId?: string }) {
  return <div className="table-wrap"><table><thead><tr><th>Evento</th><th>Área</th><th>Origem</th><th>Data e horário</th><th>Observado</th><th>Referência</th></tr></thead><tbody>
    {events.map(event => <tr key={event.id}>
      <td><a className="text-link" href={`#eventos/${event.id}${analysisId ? '/' + analysisId : ''}`}>{metrics[event.metric][0]}</a><small>{event.simulated ? 'Observação simulada do período' : ''}</small></td>
      <td>{areaName(metrics[event.metric][1])}</td><td>{event.scope}</td><td>{formatDate(event.observed_at)}</td><td>{formatMetric(event.metric, event.value)}</td><td>{formatMetric(event.metric, event.baseline)}</td>
    </tr>)}</tbody></table></div>
}

export function Events({ events, eventId }: { events: Event[]; eventId?: string }) {
  const [search, setSearch] = useState('')
  const [area, setArea] = useState('')
  const [metric, setMetric] = useState('')
  const areas = [...new Set(events.map(event => metrics[event.metric][1]))].sort()
  const event = eventId ? events.find(item => item.id === eventId) : undefined
  const filtered = events.filter(item => {
    const [label, category] = metrics[item.metric]
    return (!area || category === area) && (!metric || item.metric === metric)
      && normalize(`${label} ${category} ${item.scope} ${item.id} ${item.metric}`).includes(normalize(search))
  })
  if (eventId) return <section className="panel"><a className="text-link" href="#eventos">Todos os eventos</a>
    {event ? <div className="event-detail"><h2>{metrics[event.metric][0]}</h2><p>Observação simulada de {metrics[event.metric][0].toLocaleLowerCase('pt-BR')} no escopo {event.scope}, comparada com a referência do período.</p>
      <dl><dt>Identificador</dt><dd>{event.id}</dd><dt>Tipo</dt><dd>{metrics[event.metric][0]}</dd><dt>Área</dt><dd>{areaName(metrics[event.metric][1])}</dd><dt>Origem</dt><dd>Escopo {event.scope} · Simulado</dd><dt>Data e horário</dt><dd>{formatDate(event.observed_at)}</dd><dt>Valor observado</dt><dd>{formatMetric(event.metric, event.value)}</dd><dt>Referência</dt><dd>{formatMetric(event.metric, event.baseline)}</dd>{event.volume !== null && <><dt>Volume de sessões</dt><dd>{number(event.volume)}</dd></>}</dl></div>
      : <Empty title="Evento não encontrado" />}
  </section>
  return <section className="panel"><div className="filters">
    <label className="search"><Search size={17} /><input type="search" placeholder="Buscar eventos…" value={search} onChange={e => setSearch(e.target.value)} aria-label="Buscar eventos" /></label>
    <select aria-label="Filtrar área" value={area} onChange={e => setArea(e.target.value)}><option value="">Todas as áreas</option>{areas.map(item => <option key={item} value={item}>{areaName(item)}</option>)}</select>
    <select aria-label="Filtrar tipo" value={metric} onChange={e => setMetric(e.target.value)}><option value="">Todos os tipos</option>{Object.entries(metrics).map(([id, [label]]) => <option key={id} value={id}>{label}</option>)}</select>
  </div><p className="list-count">{number(filtered.length)} evento(s)</p>
  {filtered.length ? <EventTable events={filtered} /> : <Empty title={events.length ? 'Nenhum evento corresponde aos filtros' : 'Nenhum evento registrado'}>{!events.length && <a className="text-link" href="#simulador">Abrir simulador</a>}</Empty>}</section>
}

export function IncidentTable({ incidents, dates, compact = false }: { incidents: IncidentRecord[]; dates: Map<string, string>; compact?: boolean }) {
  return <div className="table-wrap"><table><thead><tr><th>Incidente</th><th>Gravidade</th><th>Áreas afetadas</th><th>{compact ? 'Status' : 'Data e horário'}</th></tr></thead>
    <tbody>{incidents.map(item => <tr key={item.id}>
      <td><a className="text-link" href={`#incidentes/${item.id}`}>{scenarios[item.kind].title}</a>{!compact && <small>{item.possible_cause}</small>}</td>
      <td><Badge severity={item.severity} /></td><td>{item.affected_areas.map(areaName).join(', ')}</td>
      <td>{compact ? 'Revisão pendente' : dates.has(item.analysis_id) ? formatDate(dates.get(item.analysis_id)!) : '—'}{!compact && <small>Revisão pendente · {provenance(item)}</small>}</td>
    </tr>)}</tbody></table></div>
}

export function Incidents({ incidents, dates }: { incidents: IncidentRecord[]; dates: Map<string, string> }) {
  const [search, setSearch] = useState('')
  const [severity, setSeverity] = useState<Severity | ''>('')
  const filtered = incidents.filter(item => (!severity || item.severity === severity)
    && normalize(`${scenarios[item.kind].title} ${item.possible_cause} ${item.affected_areas.join(' ')} ${item.scope}`).includes(normalize(search)))
  return <section className="panel"><div className="filters">
    <label className="search"><Search size={17} /><input type="search" placeholder="Buscar incidentes…" value={search} onChange={e => setSearch(e.target.value)} aria-label="Buscar incidentes" /></label>
    <select aria-label="Filtrar gravidade" value={severity} onChange={e => setSeverity(e.target.value as Severity | '')}><option value="">Todas as gravidades</option>{Object.entries(severityLabels).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select>
  </div><p className="list-count">{number(filtered.length)} incidente(s)</p>
  {filtered.length ? <IncidentTable incidents={filtered} dates={dates} /> : <Empty title={incidents.length ? 'Nenhum incidente corresponde aos filtros' : 'Nenhum incidente registrado'}>{!incidents.length && <a className="text-link" href="#simulador">Abrir simulador</a>}</Empty>}</section>
}
