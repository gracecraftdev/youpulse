import { FlaskConical, GitMerge, ShieldCheck, Users } from 'lucide-react'
import { PanelTitle } from './components'

const sections = [
  { title: 'Problema e objetivo', icon: FlaskConical, body: 'Em um e-commerce, tecnologia, atendimento e financeiro podem observar efeitos distintos do mesmo problema. O YouPulse reúne esses sinais para apoiar a triagem e orientar uma investigação preventiva.' },
  { title: 'Análise híbrida', icon: GitMerge, body: 'Regras comparam as métricas com suas referências e correlacionam observações de um mesmo escopo em uma janela de 60 minutos. Quando disponível, a IA generativa pode enriquecer hipóteses e recomendações, citando as evidências.' },
  { title: 'Públicos beneficiados', icon: Users, body: 'Equipes de tecnologia, atendimento, vendas, financeiro e logística ganham uma visão compartilhada. A investigação pode orientar ações para compradores, produtores e creators.' },
  { title: 'Limitações e cuidados éticos', icon: ShieldCheck, body: 'Os dados são fictícios. A cobertura é limitada aos padrões demonstrados e correlação não comprova causalidade. Estimativas dependem das métricas disponíveis. As hipóteses e recomendações exigem validação humana antes de qualquer ação.' },
]

export default function About() {
  return <div className="stack">
    <section className="panel about-hero"><img src="/pulse.svg" alt="" width="56" height="56" /><h2>Inteligência que conecta sinais antes que se tornem crises.</h2><p>Protótipo independente desenvolvido para o Desafio de Inovação do Programa de Estágio YouShop 2027.</p></section>
    <div className="two-col">{sections.map(({ title, icon: Icon, body }) => <section key={title} className="panel about-card"><div className="icon-square lime"><Icon size={21} /></div><PanelTitle title={title} /><p>{body}</p></section>)}</div>
  </div>
}
