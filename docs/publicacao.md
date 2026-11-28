# Publicação do YouPulse

## Render

O [Blueprint](../render.yaml) descreve um Web Service Python no plano gratuito, com deploy automático desativado. Aponte a integração Git para a branch aprovada para publicação. Os mesmos parâmetros podem ser configurados em um Web Service existente.

| Configuração | Valor |
| --- | --- |
| Root Directory | `backend` |
| Python | `3.14.8`, a mesma versão usada nos testes locais |
| Build | `python -m pip install -r requirements.txt` |
| Start | `uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1 --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-}" --no-server-header --no-access-log` |
| Health check | `/health` |
| `YOUPULSE_ENV` | `production` |
| `YOUPULSE_CORS_ORIGINS` | Origens completas autorizadas, separadas por vírgulas. Informe a URL HTTPS do frontend sem barra final. |
| `YOUPULSE_AI_API_KEY` | Chave Groq armazenada no painel do Render. Vazia deixa a demonstração em modo determinístico. |
| `YOUPULSE_AI_MODEL` | `openai/gpt-oss-20b` |
| `YOUPULSE_AI_BASE_URL` | `https://api.groq.com/openai/v1` |
| `YOUPULSE_DB_PATH` | Opcional. O padrão é `backend/youpulse.sqlite3` dentro do serviço. |

O SQLite no sistema de arquivos efêmero pode perder o histórico em reinicializações, substituições da instância e novos deploys. Use um banco inicial vazio e dados exclusivamente fictícios. O Blueprint não provisiona disco ou banco adicional. [FastAPI no Render](https://render.com/docs/deploy-fastapi) · [Versão do Python](https://render.com/docs/python-version) · [Sistema de arquivos efêmero](https://render.com/docs/deploys#ephemeral-filesystem)

## Vercel

Defina **Root Directory** como `frontend`. A [configuração da Vercel](../frontend/vercel.json) define preset Vite, instalação com `npm ci`, build com `npm run build`, saída em `dist` e cabeçalhos de segurança. Use Node.js 22.12 ou superior em uma linha suportada pela plataforma.

Configure `VITE_API_URL` com a URL HTTPS do backend do Render. O Vite injeta somente essa variável pública no código do navegador. As rotas do frontend usam fragmentos como `/#simulador`, que dispensam regra de rewrite. [Configuração de builds na Vercel](https://vercel.com/docs/builds/configure-a-build)

## Proteções da demonstração

O histórico é compartilhado para consulta pública. Visitantes podem gerar novos resultados fictícios ou reanalisar o lote mais recente. A API bloqueia reset e envio de eventos próprios em produção, inclusive pela rota legada. O ambiente de desenvolvimento mantém esses recursos e permite `http://localhost:5173` por padrão.

| Variável | Padrão | Efeito |
| --- | --- | --- |
| `YOUPULSE_ANALYSES_PER_MINUTE` | 5 | Admissões em janela móvel por cliente |
| `YOUPULSE_ANALYSES_PER_HOUR` | 20 | Admissões em janela móvel por cliente |
| `YOUPULSE_AI_CALLS_PER_HOUR` | 60 | Orçamento de chamadas externas por processo. Use 0 para forçar o modo de regras. |
| `YOUPULSE_MAX_CONCURRENT_ANALYSES` | 2 | Análises simultâneas por processo |
| `YOUPULSE_MAX_BODY_BYTES` | 65536 | Tamanho máximo do corpo de um POST |

Requisições barradas pela cota de análise ou pela concorrência recebem HTTP 429 e `Retry-After`. A cota do provedor é aplicada por chamada. Quando ela é atingida ou a Groq retorna 429, a API continua com as regras. Os contadores ficam em memória e reiniciam com o processo. Mantenha um único worker e uma única instância neste MVP.

A identificação de cliente usa o endereço de conexão fornecido pelo Uvicorn. Cabeçalhos encaminhados ficam sem confiança por padrão no Blueprint. Com um proxy compartilhado, visitantes podem compartilhar cotas. Para distinguir os clientes, configure `FORWARDED_ALLOW_IPS` apenas com IPs ou CIDRs de ingresso verificados e confirme o comportamento do encaminhamento na hospedagem. A aplicação rejeita o curinga em produção. [Configurações do Uvicorn](https://www.uvicorn.org/settings/#http)

Após publicar, confira `/health`, `/docs`, a origem HTTPS da interface e os quatro cenários. Verifique que reset retorna 403 e que as cotas locais e do provedor têm o comportamento esperado.
