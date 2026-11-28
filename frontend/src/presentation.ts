import { Activity, CreditCard, Link2, PackageCheck } from 'lucide-react'
import type { Incident, Metric, Severity } from './api'

export const severityLabels: Record<Severity, string> = {
  'crítico': 'Crítico', alto: 'Alto', moderado: 'Moderado', baixo: 'Baixo', normal: 'Normal',
}
export const severityColors: Record<Severity, string> = {
  'crítico': '#f87171', alto: '#fb923c', moderado: '#facc15', baixo: '#60a5fa', normal: '#4ade80',
}
export const scenarios = {
  checkout: { title: 'Falha no checkout', icon: CreditCard, description: 'Investigue como erros de pagamento podem coincidir com queda na conversão, reclamações e redução nas comissões.' },
  tracking: { title: 'Falha no rastreamento', icon: Link2, description: 'Compare vendas concluídas com as comissões sem atribuição e as divergências nos registros financeiros.' },
  delivery: { title: 'Problemas de entrega', icon: PackageCheck, description: 'Acompanhe a relação entre atrasos, reclamações de compradores e pedidos de reembolso.' },
  normal: { title: 'Operação normal', icon: Activity, description: 'Observe como o motor se comporta quando as métricas ficam dentro dos limiares esperados.' },
}

const dates = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
const numbers = new Intl.NumberFormat('pt-BR')
export const formatDate = (value: string) => dates.format(new Date(value))
export const number = (value: number) => numbers.format(value)
export const formatMetric = (metric: Metric, value: number) => metric === 'conversao' ? `${number(value / 100)}%` : number(value)
export const areaName = (area: string) => area.charAt(0).toLocaleUpperCase('pt-BR') + area.slice(1)
export const normalize = (value: string) => value.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLocaleLowerCase('pt-BR').trim()

export function provenance(incident: Incident) {
  if (incident.analysis_method === 'híbrida' && incident.ai_status === 'aplicada') return 'Enriquecida por IA generativa'
  return incident.ai_status === 'indisponível' ? 'Fallback · IA indisponível' : 'Motor determinístico'
}
