import { useRef } from 'react'
import { FlaskConical, LoaderCircle, Play, Trash2 } from 'lucide-react'
import type { Analysis, Scenario, ScenarioId } from './api'
import { EventTable } from './Collections'
import { Badge, Empty, PanelTitle, SignalConnection } from './components'
import { formatDate, number, provenance, scenarios } from './presentation'

export function Simulator({ catalog, result, busy, online, resetEnabled, run, reset }: {
  catalog: Scenario[]; result: Analysis | null; busy: string | null; online: boolean; resetEnabled: boolean
  run: (id: ScenarioId) => void; reset: () => void
}) {
  const confirmation = useRef<HTMLDialogElement>(null)
  return <div className="stack">
    <div className="scenario-grid">{catalog.map(item => {
      const { icon: Icon, description } = scenarios[item.id]
      return <section className="panel scenario-card" key={item.id}><div className="icon-square lime"><Icon size={21} /></div>
        <h2>{item.name}</h2><p>{description}</p>
        <button className="button secondary" disabled={!!busy || !online} onClick={() => run(item.id)}>
          {busy === item.id ? <LoaderCircle size={16} className="animate-spin" /> : <Play size={16} />}{busy === item.id ? 'Executando…' : 'Executar simulação'}
        </button>
      </section>
    })}</div>
    {!catalog.length && <section className="panel"><Empty title="Nenhum cenário disponível" /></section>}
    {result && <>
      <section className="panel" aria-label="Resultado da execução"><PanelTitle title="Resultado da execução" subtitle={formatDate(result.created_at)} action={<Badge severity={result.severity} />} />
        <p>{result.summary}</p><div className="chips"><span>{number(result.events.length)} eventos</span><span>{number(result.anomalies.length)} anomalias</span><span>{number(result.incidents.length)} incidentes</span><span>{result.analysis_method === 'híbrida' ? 'Análise híbrida' : 'Motor determinístico'}</span></div>
        {result.incidents.length ? <ul className="recommendations">{result.incidents.map(item => <li key={item.id}>
          <div className="flex flex-wrap items-center gap-2"><a href={`#incidentes/${item.id}`}>{scenarios[item.kind].title}</a><Badge severity={item.severity} /></div><small>{provenance(item)}</small>
          <ul className="bullets">{item.preventive_actions.map(action => <li key={action}>{action}</li>)}</ul><a className="text-link" href={`#incidentes/${item.id}`}>Ver detalhes do incidente</a>
        </li>)}</ul> : <Empty title="Nenhum incidente identificado" />}
      </section>
      {result.incidents.map(item => <SignalConnection incident={item} analysisId={result.id} key={item.id} />)}
      <section className="panel"><PanelTitle title="Eventos do último lote" subtitle="Registros simulados retornados pela API" />{result.events.length ? <EventTable events={result.events} analysisId={result.id} /> : <Empty title="Nenhum evento no lote" />}</section>
    </>}
    <section className="panel reset-panel"><div className="icon-square red"><FlaskConical size={20} /></div><div><h2>Dados demonstrativos</h2><p>{resetEnabled ? 'Limpe os eventos, incidentes e análises salvos neste ambiente.' : 'O histórico é compartilhado. A limpeza está desativada neste ambiente.'}</p></div>{resetEnabled && <button className="button danger" disabled={!!busy || !online} onClick={() => confirmation.current?.showModal()}><Trash2 size={16} /> Limpar dados</button>}</section>
    <dialog ref={confirmation} aria-labelledby="reset-title"><h2 id="reset-title">Limpar dados demonstrativos?</h2><p>Os eventos, incidentes e análises salvos nesta demonstração serão excluídos.</p>
      <div className="dialog-actions"><button className="button secondary" autoFocus onClick={() => confirmation.current?.close()}>Cancelar</button><button className="button danger" onClick={() => { confirmation.current?.close(); reset() }}>Confirmar limpeza</button></div></dialog>
  </div>
}
