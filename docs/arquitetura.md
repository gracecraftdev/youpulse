# Arquitetura e limites do YouPulse

## Hipótese do problema

Em um e-commerce, cada área pode observar só uma parte de um problema. Um aumento de erros de pagamento pode aparecer primeiro em tecnologia, enquanto atendimento observa reclamações e creators percebem comissões menores. A hipótese do YouPulse é que reunir esses sinais numa mesma janela facilita a triagem e orienta uma investigação mais cedo. Os cenários ilustram essa hipótese com dados fictícios. O projeto não realizou validação empírica com operações da YouShop.

## Fluxo da análise

1. A API FastAPI recebe um lote validado pelo Pydantic ou pede ao simulador que gere observações fictícias de um cenário.
2. O analisador compara cada valor com sua referência, correlaciona métricas previstas pelas regras no mesmo escopo e classifica a gravidade. Cada evidência aponta para o ID, a métrica, o horário e os valores do evento original.
3. Se houver incidente e a integração estiver configurada, o serviço de IA faz uma chamada HTTPX com timeout e recebe uma resposta JSON. O Pydantic valida a estrutura, e o backend confere se cada conclusão cita IDs presentes no incidente. São enviados apenas o tipo de incidente e as evidências estruturadas. Eventos e métricas são dados de entrada. As instruções do modelo são fixas no backend.
4. O repositório salva a execução como um registro atômico no SQLite, com eventos, incidentes, resultado e cenário quando aplicável. As consultas de eventos e incidentes leem esses registros, e o painel calcula os totais a partir deles. O registro original preserva as evidências de cada execução.
5. O incidente fica com revisão humana pendente. A pessoa responsável deve conferir os eventos, testar as hipóteses e decidir se aplica as recomendações. A API não executa medidas operacionais automaticamente.

## Limites e cuidados

- As regras cobrem os três padrões demonstrados, a janela é fixa e a referência vem de cada evento. A qualidade das correlações depende da comparabilidade entre períodos e da escolha do escopo. Horários próximos, por si só, não comprovam causalidade.
- Os impactos são estimativas contra a referência. Para estimar a diferença de conversões, o volume de sessões é necessário. Não foram inferidos valores financeiros nem dados internos da YouShop.
- O rótulo de dados simulados se aplica também aos eventos analisados com IA real. O enriquecimento validado confirma o formato e a existência das referências. A interpretação e as recomendações ainda precisam de revisão humana.
- Use somente dados fictícios, inclusive no identificador de escopo. Mantenha a chave no ambiente do backend. Se configurar um provedor externo, use HTTPS. A indisponibilidade do provedor preserva o resultado local.
- Na demonstração local, a rota de reset exclui os registros do SQLite. Em produção, o histórico fictício é público e compartilhado, o reset está bloqueado e os resultados existentes são preservados. A API não possui autenticação. CORS limita o acesso pelo navegador e não autentica clientes.

## Possibilidades de evolução

- Calibrar limiares por métrica e perfil de operação com dados autorizados e períodos comparáveis.
- Adicionar linhas de base sazonais e regras para distinguir episódios recorrentes e sobrepostos.
- Registrar a revisão humana, as hipóteses descartadas e as decisões tomadas, com auditoria.
- Medir precisão dos alertas e tempo de triagem com protocolo de avaliação documentado.
