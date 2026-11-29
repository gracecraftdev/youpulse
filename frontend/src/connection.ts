import { probeHealth } from './api'

const startupTimeout = 180000
const retryDelays = [1000, 2000, 4000, 8000, 12000, 16000, 20000, 25000, 30000, 40000]

function wait(delay: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    signal.throwIfAborted()
    const timer = setTimeout(() => {
      signal.removeEventListener('abort', abort)
      resolve()
    }, delay)
    function abort() {
      clearTimeout(timer)
      reject(signal.reason)
    }
    signal.addEventListener('abort', abort, { once: true })
  })
}

export async function connectToApi(signal: AbortSignal, onStarting: () => void): Promise<boolean> {
  // React StrictMode discards its first effect before this microtask runs.
  await Promise.resolve()
  signal.throwIfAborted()

  const deadline = new AbortController()
  const expiresAt = Date.now() + startupTimeout
  const timeout = setTimeout(() => deadline.abort(), startupTimeout)
  const attemptSignal = AbortSignal.any([signal, deadline.signal])
  const showStarting = setTimeout(() => {
    if (!attemptSignal.aborted) onStarting()
  }, 400)

  try {
    for (let attempt = 0; attempt <= retryDelays.length; attempt++) {
      attemptSignal.throwIfAborted()
      if (Date.now() >= expiresAt) return false

      try {
        const health = await probeHealth(attemptSignal)
        attemptSignal.throwIfAborted()
        if (Date.now() >= expiresAt) return false
        if (health !== 'retry') return health === 'ready'
      } catch (failure) {
        attemptSignal.throwIfAborted()
        if (!(failure instanceof TypeError || (failure instanceof DOMException && failure.name === 'TimeoutError'))) throw failure
      }

      if (attempt === retryDelays.length) return false
      await wait(retryDelays[attempt], attemptSignal)
    }
    return false
  } catch {
    signal.throwIfAborted()
    return false
  } finally {
    clearTimeout(timeout)
    clearTimeout(showStarting)
  }
}
