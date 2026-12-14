import type {
  FaultInjectionConfig,
  HealthInfo,
  PresetBatch,
  ProductSpec,
  QASignOff,
  RunState,
  RunSummary,
  TraceEvent,
} from './types'

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(apiUrl(path), init)
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

export const getHealth = () => fetchJson<HealthInfo>('/api/health')
export const getSpecs = () => fetchJson<ProductSpec[]>('/api/specs')
export const getPresets = () => fetchJson<PresetBatch[]>('/api/presets')
export const listRuns = () => fetchJson<RunSummary[]>('/api/runs')
export const getRun = (runId: string) => fetchJson<RunState>(`/api/runs/${runId}`)

export const startPresetRun = (
  submission: PresetBatch['submission'],
  faultInjection: FaultInjectionConfig,
) =>
  fetchJson<{ run_id: string; status: string }>('/api/runs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...submission, fault_injection: faultInjection }),
  })

export const startUploadRun = (
  file: File,
  lotId: string,
  productCode: string,
  productionLine: string,
  faultInjection: FaultInjectionConfig,
) => {
  const fd = new FormData()
  fd.append('file', file)
  fd.append('lot_id', lotId)
  fd.append('product_code', productCode)
  fd.append('production_line', productionLine)
  fd.append('fault_injection_json', JSON.stringify(faultInjection))
  return fetchJson<{ run_id: string; status: string }>('/api/runs/upload', {
    method: 'POST',
    body: fd,
  })
}

export const submitSignOff = (runId: string, signoff: QASignOff) =>
  fetchJson<RunState>(`/api/runs/${runId}/signoff`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(signoff),
  })

export function subscribeRunStream(
  runId: string,
  onEvent: (evt: TraceEvent) => void,
  onDone: (finalState: RunState) => void,
  onError: (err: unknown) => void,
): () => void {
  const es = new EventSource(apiUrl(`/api/runs/${runId}/stream`))

  es.onmessage = (msg) => {
    try {
      const evt = JSON.parse(msg.data) as TraceEvent
      onEvent(evt)
    } catch {
      // ignore malformed keepalive
    }
  }

  es.addEventListener('done', (msg) => {
    try {
      const finalState = JSON.parse((msg as MessageEvent).data) as RunState
      onDone(finalState)
    } catch (e) {
      onError(e)
    } finally {
      es.close()
    }
  })

  es.onerror = (err) => {
    es.close()
    onError(err)
  }

  return () => es.close()
}
