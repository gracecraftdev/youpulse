# YouPulse

**Inteligência que conecta sinais antes que se tornem crises.**

Protótipo independente para o Desafio de Inovação do Programa de Estágio YouShop 2027. O YouPulse correlaciona métricas operacionais de tecnologia, atendimento, financeiro, vendas, produtores e creators. Todos os eventos e impactos dos cenários são fictícios.

## Executar no PowerShell

### Backend

No diretório raiz do projeto, com o ambiente virtual existente:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

A documentação interativa está em [Swagger UI](http://127.0.0.1:8000/docs). O SQLite é inicializado durante a partida em `backend/youpulse.sqlite3` por padrão.

Em um ambiente virtual novo, instale as dependências com `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` antes de iniciar. Para executar os testes dentro de `backend` com arquivos temporários no workspace:

```powershell
$diretorioTemporario = Join-Path '.pytest_cache' ([guid]::NewGuid().ToString())
.\.venv\Scripts\python.exe -m pytest --basetemp $diretorioTemporario
```

### Frontend

Com o backend em execução, abra outro terminal PowerShell na raiz do projeto. Use Node.js 22.12 ou superior.

```powershell
Set-Location frontend
Copy-Item .env.example .env.local
npm.cmd ci
npm.cmd run dev
```

Abra [http://localhost:5173](http://localhost:5173). `VITE_API_URL` indica a URL do backend e, por padrão, usa `http://127.0.0.1:8000`. Use `YOUPULSE_CORS_ORIGINS` no backend se servir a interface por outra origem. Credenciais de IA ficam no backend.

No simulador, execute um cenário para popular a visão geral. Abra um incidente para consultar a **Conexão de sinais** e acessar os eventos da execução original. **Reanalisar lote** usa os eventos da execução mais recente. **Limpar dados** exige confirmação e remove os registros demonstrativos.

No diretório `frontend`, execute `npm.cmd run typecheck`, `npm.cmd run lint` e `npm.cmd run build`. O bundle de produção fica em `frontend/dist`.

## Demonstrar os cenários

Com o servidor em execução, rode em outro terminal:

```powershell
$uri = 'http://127.0.0.1:8000'
foreach ($cenario in 'checkout', 'tracking', 'delivery', 'normal') {
    $resultado = Invoke-RestMethod -Method Post -Uri "$uri/api/scenarios/$cenario/run"
    $resultado | ConvertTo-Json -Depth 12
}
```

| Cenário | Resultado esperado |
| --- | --- |
| `checkout` | Crítico. Erros de pagamento, queda de conversão, reclamações e redução de comissões. |
| `tracking` | Alto. Vendas concluídas, comissões sem atribuição, reclamações de creators e divergências financeiras. |
| `delivery` | Crítico. Atrasos, reclamações, reembolsos e produtores afetados. |
| `normal` | Normal. Métricas dentro dos limiares e lista de incidentes vazia. |

## API

| Operação | Rota |
| --- | --- |
| Consultar informações do projeto | `GET /` |
| Checar a disponibilidade da API e do SQLite | `GET /health` |
| Listar cenários simulados | `GET /api/scenarios` |
| Executar e salvar um cenário | `POST /api/scenarios/{scenario_id}/run` |
| Listar eventos simulados | `GET /api/events` |
| Listar incidentes | `GET /api/incidents` |
| Consultar detalhes e evidências | `GET /api/incidents/{incident_id}` |
| Consultar totais, distribuição por gravidade e análise mais recente | `GET /api/dashboard` |
| Analisar até 200 eventos fictícios ou reanalisar o último lote | `POST /api/analyze` |
| Limpar todos os dados da demonstração local | `POST /api/reset` |
| Consultar histórico paginado, incluindo simulações | `GET /analyses` |
| Consultar a execução original de uma análise | `GET /analyses/{analysis_id}` |

As listagens de eventos, incidentes e análises aceitam `limit` (padrão 20, máximo 100) e `offset` (padrão 0). O painel conta eventos distintos por ID e incidentes por execução. Uma reanálise gera um resultado e, se houver evidências, novos registros de incidente.

`POST /api/analyze` reanalisa os eventos da execução mais recente quando chamado sem corpo. No modo local, também aceita `{"events": [...]}`. Com histórico vazio, retorna evidências insuficientes. O reset local retorna HTTP 204 e esvazia os dados demonstrativos. Na demonstração pública, reset e envio de lotes próprios retornam HTTP 403.

Cada evento recebe um UUID quando o cliente omite o ID. Na resposta, `evidence[].event_id` referencia o evento em `events[].id`. A comparação usa o valor do período observado e uma referência de período equivalente informada no próprio evento. O campo `scope` identifica a operação a correlacionar, como uma loja. Use ISO 8601 com fuso em `observed_at`. Taxas de conversão são expressas em pontos-base, em que 500 representa 5%. O volume opcional representa o número de sessões do período observado.

## Critérios do motor

- O limiar de anomalia é o maior entre o desvio mínimo da métrica e 20% da referência arredondados para cima. A direção do desvio depende da métrica.
- A correlação exige um sinal principal e uma anomalia de outra área do mesmo escopo em até 60 minutos. O motor conserva a janela mais forte de cada tipo de incidente por escopo. Vendas concluídas podem contextualizar a investigação de rastreamento.
- A gravidade é **normal** sem anomalias, **baixo** para desvios sem correlação suficiente, **moderado** com duas áreas, **alto** com três ou mais e **crítico** com quatro áreas e pelo menos três desvios de magnitude igual ou superior ao dobro de seus limiares. Uma entrada vazia retorna uma indicação explícita de evidências insuficientes.
- Impactos usam o excesso frente à referência. Para checkout, o cálculo usa a diferença entre as taxas de conversão e o volume de sessões, quando informado. A estimativa descreve a diferença observada frente à referência. A relação causal fica como hipótese para investigação.

## Configuração

Copie `backend/.env.example` para `backend/.env`. Para as variáveis de IA, os valores definidos no arquivo têm precedência sobre os herdados do terminal, inclusive quando vazios. Para SQLite e CORS, o ambiente do processo tem precedência.

| Variável | Uso |
| --- | --- |
| `YOUPULSE_AI_API_KEY` | Chave opcional, usada somente pelo backend. |
| `YOUPULSE_AI_MODEL` | Modelo configurado no provedor com suporte a JSON. |
| `YOUPULSE_AI_BASE_URL` | URL base de um provedor compatível, por padrão `https://api.openai.com/v1`. |
| `YOUPULSE_DB_PATH` | Caminho do SQLite, relativo a `backend` ou absoluto. |
| `YOUPULSE_CORS_ORIGINS` | Origens adicionais separadas por vírgulas, como `http://127.0.0.1:5173`. A origem `http://localhost:5173` já é permitida. |

A API indica `analysis_method: regras` para resultados locais e `analysis_method: híbrida` quando houve enriquecimento generativo validado. Em cada incidente, `ai_status` indica `aplicada`, `desativada` ou `indisponível`. A classificação e as estimativas são calculadas pelas regras em ambos os modos. [Referência de Chat Completions](https://developers.openai.com/api/reference/resources/chat)

Para usar a Groq, defina `YOUPULSE_AI_BASE_URL=https://api.groq.com/openai/v1`, `YOUPULSE_AI_MODEL=openai/gpt-oss-20b` e a chave do provedor em `backend/.env`. Após trocar a chave, encerre a instância anterior do Uvicorn, inicie uma única instância na porta 8000 e execute um novo checkout. A mensagem de inicialização informa se a IA está configurada e de onde veio a credencial. O backend solicita um esquema JSON estrito para esse modelo e valida o resultado com Pydantic. Em caso de fallback, registra a categoria da falha sem incluir credenciais ou o corpo da resposta.

O desenho dos componentes, a hipótese do problema, a revisão humana e os limites do MVP estão em [Arquitetura e limites](docs/arquitetura.md).

## Publicação

Consulte o [guia de publicação](docs/publicacao.md) para configurar Render e Vercel, revisar os limites da demonstração pública e conferir o comportamento esperado do SQLite.
