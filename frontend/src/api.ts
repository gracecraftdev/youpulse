export type ScenarioId = 'checkout' | 'tracking' | 'delivery' | 'normal'
export type Severity = 'crítico' | 'alto' | 'moderado' | 'baixo' | 'normal'
export type Method = 'regras' | 'híbrida'

export const metrics = {
  erros_pagamento: ['Erros de pagamento', 'tecnologia'],
  conversao: ['Conversão', 'vendas'],
  reclamacoes_compradores: ['Reclamações de compradores', 'atendimento'],
  comissoes_creators: ['Comissões de creators', 'creators'],
  vendas_concluidas: ['Vendas concluídas', 'vendas'],
  comissoes_sem_atribuicao: ['Comissões sem atribuição', 'tecnologia'],
  reclamacoes_creators: ['Reclamações de creators', 'creators'],
  divergencias_financeiras: ['Divergências financeiras', 'financeiro'],
  entregas_atrasadas: ['Entregas atrasadas', 'operações de entrega'],
  solicitacoes_reembolso: ['Solicitações de reembolso', 'financeiro'],
  produtores_afetados: ['Produtores afetados', 'produtores'],
} as const

export type Metric = keyof typeof metrics
export interface Event {
  id: string; scope: string; observed_at: string; metric: Metric
  value: number; baseline: number; volume: number | null; simulated: true
}
export interface Evidence {
  event_id: string; metric: Metric; observed_at: string; area: string
  value: number; baseline: number; delta: number; threshold: number; anomalous: boolean
}
export interface Finding { text: string; event_ids: string[] }
export interface Incident {
  id: string; kind: ScenarioId; scope: string; severity: Severity; evidence: Evidence[]
  affected_areas: string[]; affected_audiences: string[]; possible_cause: string
  preventive_actions: string[]; review_status: 'pendente'; analysis_method: Method
  ai_status: 'aplicada' | 'desativada' | 'indisponível'
  impact: { metric: string; quantity: number; method: string; event_id: string } | null
  ai_insight: { interpretation: Finding; possible_causes: Finding[]; preventive_actions: Finding[] } | null
}
export interface IncidentRecord extends Incident { analysis_id: string; simulated: true }
export interface AnalysisSummary {
  id: string; created_at: string; scenario: ScenarioId | null; simulated: true
  severity: Severity; summary: string
}
export interface Analysis extends AnalysisSummary {
  anomalies: Evidence[]; incidents: Incident[]; events: Event[]; analysis_method: Method
}
export interface Dashboard {
  simulated: true; total_events: number; total_incidents: number; total_analyses: number
  total_simulations: number; incidents_by_severity: Record<Severity, number>
  latest_analysis: AnalysisSummary | null
}
export interface Scenario { id: ScenarioId; name: string; simulated: true }

const base = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')

async function request<T>(path: string, method = 'GET', signal?: AbortSignal): Promise<T> {
  const timeout = AbortSignal.timeout(method === 'GET' ? 8000 : 120000)
  const response = await fetch(base + path, { method, signal: signal ? AbortSignal.any([timeout, signal]) : timeout })
  if (response.status === 429) {
    const seconds = Number(response.headers.get('Retry-After'))
    const wait = Number.isSafeInteger(seconds) && seconds > 0 ? ` Tente novamente em ${seconds} s.` : ' Aguarde e tente novamente.'
    throw new Error(`O limite de análises foi atingido.${wait}`)
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null
    throw new Error(typeof body?.detail === 'string' ? body.detail : `A API retornou HTTP ${response.status}.`)
  }
  return (response.status === 204 ? undefined : await response.json()) as T
}

async function listAll<T>(path: string, signal?: AbortSignal) {
  const results: T[] = []
  for (let offset = 0; ; offset += 100) {
    const page = await request<T[]>(`${path}?limit=100&offset=${offset}`, 'GET', signal)
    results.push(...page)
    if (page.length < 100) return results
  }
}

export async function probeHealth(signal: AbortSignal): Promise<'ready' | 'retry' | 'unavailable'> {
  const response = await fetch(base + '/health', {
    cache: 'no-store',
    signal: AbortSignal.any([signal, AbortSignal.timeout(12000)]),
  })
  if (!response.ok) {
    await response.body?.cancel()
    const { status } = response
    return status === 408 || status === 429 || status >= 500 ? 'retry' : 'unavailable'
  }
  try {
    const body: unknown = await response.json()
    return (body as { status?: unknown } | null)?.status === 'ok' ? 'ready' : 'retry'
  } catch (failure) {
    // The hosting proxy can serve a loading page before the API answers.
    if (failure instanceof SyntaxError) return 'retry'
    throw failure
  }
}

export const api = {
  project: (signal?: AbortSignal) => request<{ reset_enabled: boolean }>('/', 'GET', signal),
  scenarios: (signal?: AbortSignal) => request<Scenario[]>('/api/scenarios', 'GET', signal),
  dashboard: (signal?: AbortSignal) => request<Dashboard>('/api/dashboard', 'GET', signal),
  events: (signal?: AbortSignal) => listAll<Event>('/api/events', signal),
  incidents: (signal?: AbortSignal) => listAll<IncidentRecord>('/api/incidents', signal),
  history: (signal?: AbortSignal) => listAll<AnalysisSummary>('/analyses', signal),
  incident: (id: string, signal?: AbortSignal) => request<IncidentRecord>(`/api/incidents/${encodeURIComponent(id)}`, 'GET', signal),
  analysis: (id: string, signal?: AbortSignal) => request<Analysis>(`/analyses/${encodeURIComponent(id)}`, 'GET', signal),
  run: (id: ScenarioId) => request<Analysis>(`/api/scenarios/${id}/run`, 'POST'),
  analyze: () => request<Analysis>('/api/analyze', 'POST'),
  reset: () => request<void>('/api/reset', 'POST'),
}
