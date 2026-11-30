// Thin client for the local FastAPI backend.

export type Strip = { sales_paise: number; cash_paise: number; udhaar_paise: number; bills: number }
export type Nudge = { kind: string; title: string; detail: string; call: { name: string; args: Record<string, unknown> } }
export type Card = { type: string; [k: string]: any }
export type TurnResult = {
  transcript: string
  lang: string
  reply: string
  cards: Card[]
  trace: { tool: string; args?: any; status?: string }[]
  intent: null | 'retry' | 'confirm' | 'cancelled' | 'change'
  draft_id: string | null
  offline?: boolean
  model?: string
  latency_ms?: number
  cost_inr?: number
  strip?: Strip | null
  error?: string
  code?: string
  ocr_text?: string
  alias_saved?: { kind: string; id: number; alias: string }
  plan?: { name: string; args: any }[]
}
export type Skill = { id: number; name: string; calls: { name: string; args: any }[] }
export type AppState = {
  onboarded: boolean
  languages: Record<string, string>
  ui: Record<string, Record<string, string>>
  sarvam: boolean
  llm: string | null
  escalation?: string
  role?: 'owner' | 'helper'
  shop?: { name: string; shop_type: string; category?: string | null; language: string; gstin: string | null }
  tools?: string[]
  strip?: Strip | null
  nudges?: Nudge[]
}

const TOKEN_KEY = 'galla.owner'
export function getToken(): string | null {
  try { return localStorage.getItem(TOKEN_KEY) } catch { return null }
}
export function setToken(t: string | null) {
  try { t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY) } catch { /* private mode */ }
}

export class ApiError extends Error {
  status: number
  constructor(status: number, msg: string) { super(msg); this.status = status }
}

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  const t = getToken()
  if (t) headers.set('X-Owner-Token', t)
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  let r: Response
  try {
    r = await fetch(path, { ...init, headers })
  } catch (e) {
    throw new ApiError(0, 'network')
  }
  if (!r.ok) {
    let msg = r.statusText
    try { msg = (await r.json()).detail ?? msg } catch { /* ignore */ }
    throw new ApiError(r.status, String(msg))
  }
  return r.json() as Promise<T>
}

export const api = {
  state: () => req<AppState>('/api/state'),
  onboard: (b: { language: string; name: string; shop_type: string; category?: string; gstin?: string; pin: string; sample: boolean;
    items?: { name: string; price: number; unit?: string; gst_rate?: number }[] }) =>
    req<{ ok: boolean; token: string }>('/api/onboard', { method: 'POST', body: JSON.stringify(b) }),
  demo: () => req<{ token: string }>('/api/demo', { method: 'POST' }),
  importFile: (f: File) => { const fd = new FormData(); fd.append('file', f); return req<any>('/api/import', { method: 'POST', body: fd }) },
  ownerLogin: (pin: string) => req<{ token: string }>('/api/owner-login', { method: 'POST', body: JSON.stringify({ pin }) }),
  turn: (b: { text: string; channel?: string; pending_draft_id?: string | null; edit_draft_id?: string | null; direct?: any }) =>
    req<TurnResult>('/api/turn', { method: 'POST', body: JSON.stringify(b) }),
  voice: (audio: Blob, pending?: string | null, edit?: string | null) => {
    const fd = new FormData()
    fd.append('audio', audio, audio.type.includes('wav') ? 'speech.wav' : audio.type.includes('mp4') ? 'speech.m4a' : 'speech.webm')
    if (pending) fd.append('pending_draft_id', pending)
    if (edit) fd.append('edit_draft_id', edit)
    return req<TurnResult>('/api/voice', { method: 'POST', body: fd })
  },
  stt: (audio: Blob) => { const fd = new FormData(); fd.append('audio', audio, audio.type.includes('wav') ? 'speech.wav' : 'speech.webm'); return req<{ transcript: string; language: string; confidence: number }>('/api/stt', { method: 'POST', body: fd }) },
  tts: (text: string, lang: string) => req<{ audio_b64: string; mime: string }>('/api/tts', { method: 'POST', body: JSON.stringify({ text, lang }) }),
  confirm: (id: string, source: 'ui-tap' | 'ui-voice', pin?: string, lang?: string) =>
    req<{ ok: boolean; reply: string; error?: string; strip?: Strip | null; result?: any }>(`/api/drafts/${id}/confirm`, { method: 'POST', body: JSON.stringify({ source, pin, lang }) }),
  cancel: (id: string) => req<{ ok: boolean }>(`/api/drafts/${id}/cancel`, { method: 'POST' }),
  choose: (clarify_id: string, choice_id: number) => req<TurnResult>('/api/choose', { method: 'POST', body: JSON.stringify({ clarify_id, choice_id }) }),
  photo: (img: File) => { const fd = new FormData(); fd.append('image', img); return req<TurnResult>('/api/photo', { method: 'POST', body: fd }) },
  updateShop: (b: { name?: string; language?: string; shop_type?: string; category?: string; gstin?: string }) =>
    req<{ ok: boolean }>('/api/shop', { method: 'PATCH', body: JSON.stringify(b) }),
  changePin: (old_pin: string, new_pin: string) =>
    req<{ ok: boolean; token: string }>('/api/shop/pin', { method: 'POST', body: JSON.stringify({ old_pin, new_pin }) }),
  starterItems: (category: string, language: string) =>
    req<{ items: { name: string; price: number; unit: string; gst_rate: number }[] }>('/api/starter-items', { method: 'POST', body: JSON.stringify({ category, language }) }),
  skills: () => req<Skill[]>('/api/skills'),
  saveSkill: (name: string, calls: { name: string; args: any }[]) => req<Skill>('/api/skills', { method: 'POST', body: JSON.stringify({ name, calls }) }),
  deleteSkill: (id: number, pin: string) => req<{ ok: boolean }>(`/api/skills/${id}/delete`, { method: 'POST', body: JSON.stringify({ pin }) }),
  photoText: (text: string) => { const fd = new FormData(); fd.append('ocr_text', text); return req<TurnResult>('/api/photo', { method: 'POST', body: fd }) },
}

export function rs(paise: number | undefined | null): string {
  const p = Math.round(paise ?? 0)
  const neg = p < 0
  const v = Math.abs(p) / 100
  const s = v.toLocaleString('en-IN', { minimumFractionDigits: v % 1 ? 2 : 0, maximumFractionDigits: 2 })
  return (neg ? '-' : '') + '₹' + s
}

const BCP: Record<string, string> = { hi: 'hi-IN', 'hi-Latn': 'hi-IN', ta: 'ta-IN', te: 'te-IN', bn: 'bn-IN', mr: 'mr-IN', gu: 'gu-IN', kn: 'kn-IN' }
export const bcp47 = (l: string) => BCP[l] ?? 'hi-IN'

let currentAudio: HTMLAudioElement | null = null
export async function speak(text: string, lang: string, useSarvam: boolean) {
  if (!text) return
  currentAudio?.pause()
  if (useSarvam) {
    try {
      const r = await api.tts(text, lang)
      currentAudio = new Audio(`data:${r.mime};base64,${r.audio_b64}`)
      await currentAudio.play()
      return
    } catch { /* fall back to the browser voice */ }
  }
  try {
    const u = new SpeechSynthesisUtterance(text)
    u.lang = bcp47(lang)
    speechSynthesis.cancel()
    speechSynthesis.speak(u)
  } catch { /* no speech synthesis */ }
}
