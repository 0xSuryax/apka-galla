// Full-duplex voice client: streams the mic continuously to /ws/live, receives partial
// transcripts, agent turns and TTS audio. Barge-in: when the server detects the user
// starting to speak, any assistant audio stops immediately.
import { useCallback, useEffect, useRef, useState } from 'react'
import type { TurnResult } from './api'
import { getToken } from './api'
import { createSuppressor, RNNOISE_RATE } from './denoise'

// AudioWorklet: downsample mic audio to 16 kHz mono PCM s16le, post 100 ms (3200-byte) frames.
const WORKLET = `
class Pcm16 extends AudioWorkletProcessor {
  constructor() { super(); this.ratio = sampleRate / 16000; this.acc = 0; this.buf = new Int16Array(1600); this.n = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      this.acc += 1;
      if (this.acc >= this.ratio) {
        this.acc -= this.ratio;
        const v = Math.max(-1, Math.min(1, ch[i]));
        this.buf[this.n++] = v < 0 ? v * 0x8000 : v * 0x7fff;
        if (this.n === this.buf.length) { this.port.postMessage(this.buf.buffer.slice(0)); this.n = 0; }
      }
    }
    return true;
  }
}
registerProcessor('pcm16', Pcm16);
`

type Status = 'off' | 'connecting' | 'listening' | 'error'

export type LiveCallbacks = {
  onTurn: (r: TurnResult) => void
  onError: (msg: string) => void
  onEcho?: (text: string) => void
}

export function useLive(cb: LiveCallbacks) {
  const [status, setStatus] = useState<Status>('off')
  const [partial, setPartial] = useState('')
  const [userSpeaking, setUserSpeaking] = useState(false)
  const [assistantSpeaking, setAssistantSpeaking] = useState(false)
  const [denoise, setDenoise] = useState(false)
  const cleanup = useRef<() => void>(() => {})
  const ws = useRef<WebSocket | null>(null)
  const ctx = useRef<AudioContext | null>(null)
  const stream = useRef<MediaStream | null>(null)
  const audio = useRef<HTMLAudioElement | null>(null)
  const cbRef = useRef(cb)
  cbRef.current = cb

  const send = (o: object) => { if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify(o)) }

  const stopPlayback = useCallback(() => {
    if (audio.current) { audio.current.pause(); audio.current.src = ''; audio.current = null }
    setAssistantSpeaking(false)
    send({ type: 'playback', on: false })
  }, [])

  const play = useCallback((b64: string, mime: string) => {
    stopPlayback()
    const a = new Audio(`data:${mime};base64,${b64}`)
    audio.current = a
    a.onended = () => { if (audio.current === a) { audio.current = null; setAssistantSpeaking(false); send({ type: 'playback', on: false }) } }
    setAssistantSpeaking(true)
    send({ type: 'playback', on: true })
    a.play().catch(() => setAssistantSpeaking(false))
  }, [stopPlayback])

  /** Speak text that the client produced (e.g. "Bill save ho gaya") through the same
   *  interruptible player, and register it with the server's echo guard. */
  const speakText = useCallback(async (text: string, lang: string) => {
    if (!text) return
    send({ type: 'spoke', text })
    try {
      const r = await fetch('/api/tts', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, lang }) })
      if (r.ok) { const j = await r.json(); play(j.audio_b64, j.mime) }
    } catch { /* silent */ }
  }, [play])

  const stop = useCallback(() => {
    try { send({ type: 'stop' }) } catch { /* ignore */ }
    ws.current?.close(); ws.current = null
    stream.current?.getTracks().forEach((t) => t.stop()); stream.current = null
    cleanup.current(); cleanup.current = () => {}
    ctx.current?.close().catch(() => {}); ctx.current = null
    stopPlayback()
    setPartial(''); setUserSpeaking(false); setStatus('off')
  }, [stopPlayback])

  const start = useCallback(async (context: { pending: string | null; editing: string | null }) => {
    if (ws.current) return
    setStatus('connecting')
    try {
      // echo cancellation lets the user interrupt the assistant without it hearing itself
      stream.current = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      })
      // 48 kHz so RNNoise can run; the PCM worklet then downsamples to 16 kHz for Sarvam
      const ac = new AudioContext({ sampleRate: RNNOISE_RATE })
      ctx.current = ac
      await ac.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], { type: 'application/javascript' })))
      const node = new AudioWorkletNode(ac, 'pcm16')
      const sup = await createSuppressor(ac, ac.createMediaStreamSource(stream.current))
      sup.out.connect(node)
      cleanup.current = sup.destroy
      setDenoise(sup.active)

      const proto = location.protocol === 'https:' ? 'wss' : 'ws'
      const tok = getToken()
      const sock = new WebSocket(`${proto}://${location.host}/ws/live${tok ? `?token=${tok}` : ''}`)
      sock.binaryType = 'arraybuffer'
      ws.current = sock
      node.port.onmessage = (e) => { if (sock.readyState === WebSocket.OPEN) sock.send(e.data) }
      sock.onopen = () => send({ type: 'context', pending_draft_id: context.pending, edit_draft_id: context.editing })
      sock.onmessage = (m) => {
        const e = JSON.parse(m.data)
        switch (e.type) {
          case 'ready': setStatus('listening'); break
          case 'speech_start': stopPlayback(); setUserSpeaking(true); break        // barge-in
          case 'speech_end': setUserSpeaking(false); break
          case 'partial': if (e.text) setPartial(e.text); break
          case 'turn': setPartial(''); setUserSpeaking(false); cbRef.current.onTurn(e.result); break
          case 'tts': play(e.audio_b64, e.mime); break
          case 'echo_ignored': setPartial(''); cbRef.current.onEcho?.(e.text); break
          case 'error': cbRef.current.onError(e.message); if (e.fatal) stop(); break
        }
      }
      sock.onclose = () => { if (ws.current === sock) stop() }
      sock.onerror = () => { cbRef.current.onError('Live connection failed'); stop() }
    } catch (e: any) {
      cbRef.current.onError(e?.message ?? String(e))
      stop()
      setStatus('error')
    }
  }, [play, stop, stopPlayback])

  const setContext = useCallback((pending: string | null, editing: string | null) => {
    send({ type: 'context', pending_draft_id: pending, edit_draft_id: editing })
  }, [])

  useEffect(() => () => stop(), [stop])

  return { status, partial, userSpeaking, assistantSpeaking, denoise, start, stop, setContext, speakText, stopPlayback }
}
