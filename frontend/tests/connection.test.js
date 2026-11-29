import assert from 'node:assert/strict'
import { after, test } from 'node:test'
import { createServer } from 'vite'

const vite = await createServer({ configFile: false, envFile: false, server: { watch: null, ws: false } })
after(() => vite.close())
const { connectToApi } = await vite.ssrLoadModule('/src/connection.ts')
const { api } = await vite.ssrLoadModule('/src/api.ts')

const ready = () => Response.json({ status: 'ok' })
const tick = async (t, milliseconds) => {
  t.mock.timers.tick(milliseconds)
  await new Promise(resolve => setImmediate(resolve))
}

test('API disponível imediatamente faz uma única sondagem sem mostrar inicialização', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(new URL(url).pathname, '/health')
    assert.equal(options.cache, 'no-store')
    return ready()
  })
  const starting = t.mock.fn()
  assert.equal(await connectToApi(new AbortController().signal, starting), true)
  assert.equal(fetch.mock.callCount(), 1)
  assert.equal(starting.mock.callCount(), 0)
})

test('reconecta com intervalos progressivos após HTTP 503, falha de rede, timeout e HTML', async t => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  const responses = [
    () => new Response(null, { status: 503 }),
    () => { throw new TypeError('Failed to fetch') },
    () => { throw new DOMException('Timed out', 'TimeoutError') },
    () => new Response('<html>Iniciando</html>'),
    ready,
  ]
  const fetch = t.mock.method(globalThis, 'fetch', async () => responses.shift()())
  const starting = t.mock.fn()
  const connection = connectToApi(new AbortController().signal, starting)
  await tick(t, 0)
  await tick(t, 400)
  assert.equal(starting.mock.callCount(), 1)
  assert.equal(fetch.mock.callCount(), 1)
  await tick(t, 600)
  await tick(t, 2000)
  await tick(t, 4000)
  await tick(t, 8000)
  assert.equal(await connection, true)
  assert.equal(fetch.mock.callCount(), 5)
})

test('encerra a falha persistente após 11 sondagens e permite reiniciar manualmente', async t => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 503 }))
  const connection = connectToApi(new AbortController().signal, () => {})
  await tick(t, 0)
  for (const delay of [1000, 2000, 4000, 8000, 12000, 16000, 20000, 25000, 30000, 40000]) await tick(t, delay)
  assert.equal(await connection, false)
  assert.equal(fetch.mock.callCount(), 11)
  fetch.mock.mockImplementation(async () => ready())
  assert.equal(await connectToApi(new AbortController().signal, () => {}), true)
  assert.equal(fetch.mock.callCount(), 12)
})

test('HTTP 404 encerra a conexão sem novas sondagens', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 404 }))
  assert.equal(await connectToApi(new AbortController().signal, () => {}), false)
  assert.equal(fetch.mock.callCount(), 1)
})

test('cancela a sondagem pendente ao atingir 180 segundos sem abrir outra em paralelo', async t => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  const fetch = t.mock.method(globalThis, 'fetch', async (_url, { signal }) => new Promise((_, reject) => {
    signal.addEventListener('abort', () => reject(signal.reason), { once: true })
  }))
  const connection = connectToApi(new AbortController().signal, () => {})
  await tick(t, 0)
  await tick(t, 179999)
  assert.equal(fetch.mock.callCount(), 1)
  await tick(t, 1)
  assert.equal(await connection, false)
  assert.equal(fetch.mock.callCount(), 1)
})

test('descarta a montagem cancelada pelo StrictMode e cancela esperas de reconexão', async t => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 503 }))
  const discarded = new AbortController()
  const first = connectToApi(discarded.signal, () => {})
  discarded.abort()
  await assert.rejects(first, { name: 'AbortError' })

  const current = new AbortController()
  const second = connectToApi(current.signal, () => {})
  await tick(t, 0)
  assert.equal(fetch.mock.callCount(), 1)
  current.abort()
  await assert.rejects(second, { name: 'AbortError' })
  await tick(t, 180000)
  assert.equal(fetch.mock.callCount(), 1)
})

test('POST de análise com erro HTTP, timeout ou falha de rede é enviado uma só vez', async t => {
  const failures = [
    () => new Response(null, { status: 503 }),
    () => { throw new DOMException('Timed out', 'TimeoutError') },
    () => { throw new TypeError('Failed to fetch') },
  ]
  for (const failure of failures) {
    const fetch = t.mock.method(globalThis, 'fetch', async (_url, options) => {
      assert.equal(options.method, 'POST')
      return failure()
    })
    await assert.rejects(api.analyze())
    assert.equal(fetch.mock.callCount(), 1)
    fetch.mock.restore()
  }
})
