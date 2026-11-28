import type { ReactNode } from 'react'
import { Activity, ArrowDown, CircleHelp, Fingerprint, GitMerge, ListChecks, Radar, ShieldCheck } from 'lucide-react'
import { metrics, type Incident, type Severity } from './api'
import { areaName, formatDate, formatMetric, number, provenance, scenarios, severityColors, severityLabels } from './presentation'

export function Badge({ severity }: { severity: Severity }) {
  return <span className="severity" style={{ color: severityColors[severity] }}><i />{severityLabels[severity]}</span>
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="empty"><Radar size={24} aria-hidden="true" /><strong>{title}</strong>{children}</div>
}

export function PanelTitle({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) {
  return <div className="panel-heading"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</div>
}

export function SignalConnection({ incident, analysisId }: { incident: Incident; analysisId: string }) {
  return <section className="panel signal-panel" aria-label="Conexão de sinais">
    <PanelTitle title="Conexão de sinais" subtitle="Como as observações convergem para uma hipótese operacional." />
    <div className="signal-grid">
      {incident.evidence.map(item => <a key={item.event_id} href={`#eventos/${item.event_id}/${analysisId}`} className="signal-node">
        <Activity size={17} aria-hidden="true" /><span><strong>{areaName(item.area)}</strong><small>{metrics[item.metric][0]} · {formatMetric(item.metric, item.value)}</small></span>
      </a>)}
    </div>
    <div className="signal-connector"><ArrowDown size={16} aria-hidden="true" /></div>
    <div className="signal-result"><GitMerge size={20} aria-hidden="true" /><div><strong>Evidências correlacionadas</strong><small>{scenarios[incident.kind].title} · {incident.evidence.filter(item => item.anomalous).length} sinais anômalos</small></div><Badge severity={incident.severity} /></div>
    <div className="signal-connector"><ArrowDown size={16} aria-hidden="true" /></div>
    <div className="signal-outcomes">
      <div><CircleHelp size={18} aria-hidden="true" /><strong>Hipótese</strong><p>{incident.possible_cause}</p></div>
      <div><Activity size={18} aria-hidden="true" /><strong>Impacto estimado</strong><p>{incident.impact ? `${number(incident.impact.quantity)} ${incident.impact.metric}` : 'Dados insuficientes para estimar.'}</p></div>
      <div><ListChecks size={18} aria-hidden="true" /><strong>Ação recomendada</strong><p>{incident.preventive_actions[0]}</p></div>
    </div>
  </section>
}

export function IncidentDetail({ incident, analysisId, createdAt }: { incident: Incident; analysisId: string; createdAt?: string }) {
  const evidenceLink = (id: string) => <a className="text-link" href={`#eventos/${id}/${analysisId}`}>{id.slice(0, 8)}</a>
  const insight = incident.ai_status === 'aplicada' ? incident.ai_insight : null
  return <div className="stack">
    <section className="panel detail-hero">
      <div className="flex flex-wrap items-center gap-3"><Badge severity={incident.severity} /><span className="pill"><ShieldCheck size={14} /> Revisão humana pendente</span><span className="pill"><Fingerprint size={14} /> {provenance(incident)}</span></div>
      <h2>{scenarios[incident.kind].title}</h2>
      <p>{createdAt ? formatDate(createdAt) + ' · ' : ''}Escopo: {incident.scope} · Dados simulados</p>
      <div className="chips">{incident.affected_areas.map(area => <span key={area}>{areaName(area)}</span>)}</div>
      <p><strong>Públicos afetados:</strong> {incident.affected_audiences.join(', ')}</p>
    </section>
    <SignalConnection incident={incident} analysisId={analysisId} />
    <section className="panel"><PanelTitle title="Evidências observadas" subtitle="Métricas e referências usadas na correlação." />
      <div className="table-wrap"><table><thead><tr><th>Observação</th><th>Valor</th><th>Referência</th><th>Limiar</th><th>Evento de origem</th></tr></thead><tbody>
        {incident.evidence.map(item => <tr key={item.event_id}>
          <td><strong>{metrics[item.metric][0]}</strong><small>{areaName(item.area)} · {formatDate(item.observed_at)} · {item.anomalous ? 'Anomalia' : 'Contexto'} · Desvio: {item.metric === 'conversao' ? `${number(item.delta / 100)} p.p.` : number(item.delta)}</small></td><td>{formatMetric(item.metric, item.value)}</td><td>{formatMetric(item.metric, item.baseline)}</td><td>{item.metric === 'conversao' ? `${number(item.threshold / 100)} p.p.` : number(item.threshold)}</td><td>{evidenceLink(item.event_id)}</td>
        </tr>)}</tbody></table></div>
    </section>
    <div className="two-col">
      <section className="panel"><PanelTitle title="Hipótese e impacto" /><p>{incident.possible_cause}</p>{incident.impact ? <p><strong>{number(incident.impact.quantity)} {incident.impact.metric}.</strong> {incident.impact.method} Evento: {evidenceLink(incident.impact.event_id)}.</p> : <p>Dados insuficientes para estimar o impacto.</p>}</section>
      <section className="panel"><PanelTitle title="Recomendações das regras" /><ul className="bullets">{incident.preventive_actions.map(action => <li key={action}>{action}</li>)}</ul></section>
    </div>
    {insight && <section className="panel"><PanelTitle title="Enriquecimento por IA generativa" subtitle="Interpretação, hipóteses e recomendações sujeitas a revisão humana." />
      <p>{insight.interpretation.text}</p><div className="flex flex-wrap gap-2">{insight.interpretation.event_ids.map((id, index) => <span key={`${id}-${index}`}>{evidenceLink(id)}</span>)}</div>
      {([['Hipóteses da IA', insight.possible_causes], ['Ações sugeridas pela IA', insight.preventive_actions]] as const).map(([label, findings]) => <div className="finding" key={label}><h3>{label}</h3><ul className="bullets">{findings.map((finding, index) => <li key={index}>{finding.text} <span className="inline-flex flex-wrap gap-2">{finding.event_ids.map((id, i) => <span key={`${id}-${i}`}>{evidenceLink(id)}</span>)}</span></li>)}</ul></div>)}
    </section>}
  </div>
}
