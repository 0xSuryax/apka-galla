// Push-to-talk: MediaRecorder for Sarvam STT, plus the browser's speech recognizer for a
// live on-screen transcript (and as the STT fallback when no Sarvam key is configured).
import { useCallback, useEffect, useRef, useState } from 'react'
import { denoisedStream, warmDenoise } from './denoise'

type Rec = { stop: () => void; abort: () => void; onend: null | (() => void) }

export type PTTResult = {
  blob: Blob | null; browserText: string; browserConfidence: number; ms: number
  /** browser recognizer error, e.g. 'network' (needs internet), 'not-allowed', 'no-speech', 'unsupported' */
  browserError: string | null
}

export function usePushToTalk(langBcp47: string) {
  const [recording, setRecording] = useState(false)
  const [live, setLive] = useState('')
  const media = useRef<MediaRecorder | null>(null)
  const chunks = useRef<Blob[]>([])
  const rec = useRef<Rec | null>(null)
  const browser = useRef({ text: '', conf: 0, error: null as string | null, ended: false })
  const started = useRef(0)
  const stream = useRef<MediaStream | null>(null)
  const closeDenoise = useRef<() => void>(() => {})
  const session = useRef(0)  // bumps on every start/stop so a late async start can't leave the mic on

  useEffect(() => { warmDenoise() }, [])

  const start = useCallback(async () => {
    if (recording) return
    const my = ++session.current
    setLive('')
    browser.current = { text: '', conf: 0, error: null, ended: false }
    chunks.current = []
    started.current = Date.now()
    setRecording(true)

    // 1) Browser recognizer FIRST and synchronously, so the first words aren't lost while
    //    the mic/noise filter below are still starting up.
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SR) browser.current.error = 'unsupported'
    else {
      try {
        const r = new SR()
        r.lang = langBcp47
        r.interimResults = true
        r.continuous = true
        r.onresult = (ev: any) => {
          let txt = ''
          let conf = 0
          for (let i = 0; i < ev.results.length; i++) {
            txt += ev.results[i][0].transcript
            if (ev.results[i].isFinal) conf = ev.results[i][0].confidence || 0.9
          }
          browser.current.text = txt
          browser.current.conf = conf
          setLive(txt)
        }
        r.onerror = (e: any) => { if (e?.error && e.error !== 'aborted') browser.current.error = e.error }
        r.onend = () => { browser.current.ended = true }
        r.start()
        rec.current = r
      } catch { rec.current = null; browser.current.error = 'unsupported' }
    }

    // 2) Recording for Sarvam (denoised when the filter is ready).
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      if (session.current !== my) { s.getTracks().forEach((t) => t.stop()); return }  // released already
      stream.current = s
      const mime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'].find((m) => MediaRecorder.isTypeSupported?.(m)) ?? ''
      const clean = await denoisedStream(s)
      if (session.current !== my) { clean.close(); s.getTracks().forEach((t) => t.stop()); return }
      closeDenoise.current = clean.close
      const mr = new MediaRecorder(clean.stream, mime ? { mimeType: mime, audioBitsPerSecond: 32000 } : undefined)
      mr.ondataavailable = (e) => e.data.size && chunks.current.push(e.data)
      mr.start(250)
      media.current = mr
    } catch (e: any) {
      media.current = null
      if (e?.name === 'NotAllowedError') browser.current.error = 'not-allowed'
    }
  }, [recording, langBcp47])

  const stop = useCallback(async (): Promise<PTTResult> => {
    session.current++
    setRecording(false)
    const ms = Date.now() - started.current
    const mr = media.current
    media.current = null
    const blob: Blob | null = await new Promise((resolve) => {
      if (!mr || mr.state === 'inactive') return resolve(null)
      mr.onstop = () => resolve(chunks.current.length ? new Blob(chunks.current, { type: mr.mimeType || 'audio/webm' }) : null)
      mr.stop()
    })
    stream.current?.getTracks().forEach((t) => t.stop()); stream.current = null
    closeDenoise.current(); closeDenoise.current = () => {}
    // 3) Let the recognizer deliver its final words: stop it, then wait for 'end' (max 1.5 s).
    const r = rec.current
    rec.current = null
    if (r) {
      await new Promise<void>((resolve) => {
        if (browser.current.ended) return resolve()
        const t = setTimeout(resolve, 1500)
        r.onend = () => { browser.current.ended = true; clearTimeout(t); resolve() }
        try { r.stop() } catch { clearTimeout(t); resolve() }
      })
    }
    // Convert to WAV; an undecodable or near-silent-length clip is treated as "no audio"
    // (the caller then says "Dobara boliye" without spending an STT call).
    let out: Blob | null = null
    if (blob && blob.size > 1000) {
      try {
        const wav = await toWav16k(blob)
        out = wav.size > 44 + 16000 * 2 * 0.3 ? wav : null
      } catch { out = blob }  // decoder unavailable: let the server try the original
    }
    const text = browser.current.text.trim()
    return { blob: out, browserText: text, browserConfidence: browser.current.conf, ms,
      browserError: text ? null : browser.current.error }
  }, [])

  return { recording, live, setLive, start, stop }
}

/** Human message for a browser-recognizer failure when there is no Sarvam key. */
export function voiceErrorMessage(err: string | null): string | null {
  switch (err) {
    case 'network': return 'Voice needs internet: Chrome sends speech to Google for recognition. Type instead, or set SARVAM_API_KEY.'
    case 'not-allowed': case 'service-not-allowed': return 'Microphone is blocked. Allow the mic for this site in the browser settings.'
    case 'unsupported': return 'This browser has no speech recognition. Use Chrome, or set SARVAM_API_KEY.'
    case 'language-not-supported': return 'This browser cannot recognise this language. Set SARVAM_API_KEY for all 22 Indian languages.'
    case 'audio-capture': return 'No microphone found.'
    default: return null
  }
}

// Sarvam can't always read Chrome's MediaRecorder WebM (no duration header). Decode in the
// browser and re-encode as 16 kHz mono 16-bit PCM WAV, which every STT accepts (~32 KB/s).
export async function toWav16k(input: Blob): Promise<Blob> {
  const buf = await input.arrayBuffer()
  const AC: typeof AudioContext = (window as any).AudioContext || (window as any).webkitAudioContext
  const ctx = new AC()
  let decoded: AudioBuffer
  try { decoded = await ctx.decodeAudioData(buf.slice(0)) } finally { ctx.close().catch(() => {}) }
  const rate = 16000
  const frames = Math.max(1, Math.ceil(decoded.duration * rate))
  const off = new OfflineAudioContext(1, frames, rate)
  const src = off.createBufferSource()
  src.buffer = decoded
  src.connect(off.destination)
  src.start()
  const pcm = (await off.startRendering()).getChannelData(0)
  const out = new DataView(new ArrayBuffer(44 + pcm.length * 2))
  const w = (o: number, t: string) => { for (let i = 0; i < t.length; i++) out.setUint8(o + i, t.charCodeAt(i)) }
  w(0, 'RIFF'); out.setUint32(4, 36 + pcm.length * 2, true); w(8, 'WAVE')
  w(12, 'fmt '); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true)
  out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true)
  w(36, 'data'); out.setUint32(40, pcm.length * 2, true)
  for (let i = 0; i < pcm.length; i++) {
    const v = Math.max(-1, Math.min(1, pcm[i]))
    out.setInt16(44 + i * 2, v < 0 ? v * 0x8000 : v * 0x7fff, true)
  }
  return new Blob([out], { type: 'audio/wav' })
}
