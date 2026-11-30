// Background-noise suppression for the counter: RNNoise (Xiph's recurrent-network
// suppressor, compiled to WASM, MIT-licensed wrapper) running in an AudioWorklet on the
// phone itself, before any audio leaves the device.
//
// Krisp (what Discord uses) is a commercial SDK available only under a license from Krisp.
// To use it instead, implement `createSuppressor` with the Krisp Web SDK's AudioWorklet
// node and keep the same return shape; nothing else in the app needs to change.
import { RnnoiseWorkletNode, loadRnnoise } from '@sapphi-red/web-noise-suppressor'
import rnnoiseWorkletPath from '@sapphi-red/web-noise-suppressor/rnnoiseWorklet.js?url'
import rnnoiseWasmPath from '@sapphi-red/web-noise-suppressor/rnnoise.wasm?url'
import rnnoiseSimdWasmPath from '@sapphi-red/web-noise-suppressor/rnnoise_simd.wasm?url'

export const RNNOISE_RATE = 48000 // RNNoise assumes 48 kHz

let wasm: Promise<ArrayBuffer> | null = null
const loadedFor = new WeakSet<BaseAudioContext>()

export function noiseSuppressionEnabled(): boolean {
  try { return localStorage.getItem('galla.denoise') !== 'off' } catch { return true }
}
export function setNoiseSuppression(on: boolean) {
  try { localStorage.setItem('galla.denoise', on ? 'on' : 'off') } catch { /* private mode */ }
}

/** Fetch + compile the RNNoise WASM ahead of the first mic press, so starting a recording
 *  doesn't wait on a download. */
export function warmDenoise() {
  if (!noiseSuppressionEnabled() || wasm) return
  wasm = loadRnnoise({ url: rnnoiseWasmPath, simdUrl: rnnoiseSimdWasmPath })
  wasm.catch(() => { wasm = null })
}

/** Insert the suppressor after `source`. Returns the node to connect onward (or the source
 *  itself if suppression is off or unavailable, so callers never break). */
export async function createSuppressor(ctx: AudioContext, source: AudioNode): Promise<{ out: AudioNode; destroy: () => void; active: boolean }> {
  if (!noiseSuppressionEnabled() || ctx.sampleRate !== RNNOISE_RATE || !ctx.audioWorklet) {
    return { out: source, destroy: () => {}, active: false }
  }
  try {
    wasm ??= loadRnnoise({ url: rnnoiseWasmPath, simdUrl: rnnoiseSimdWasmPath })
    const binary = await wasm
    if (!loadedFor.has(ctx)) { await ctx.audioWorklet.addModule(rnnoiseWorkletPath); loadedFor.add(ctx) }
    const node = new RnnoiseWorkletNode(ctx, { maxChannels: 1, wasmBinary: binary })
    source.connect(node)
    return { out: node, destroy: () => { try { node.destroy() } catch { /* ignore */ } }, active: true }
  } catch {
    wasm = null
    return { out: source, destroy: () => {}, active: false }
  }
}

/** For MediaRecorder-based push-to-talk: returns a denoised copy of the mic stream. */
export async function denoisedStream(raw: MediaStream): Promise<{ stream: MediaStream; close: () => void; active: boolean }> {
  if (!noiseSuppressionEnabled()) return { stream: raw, close: () => {}, active: false }
  try {
    const ctx = new AudioContext({ sampleRate: RNNOISE_RATE })
    // Created after the mic-permission await, the context can start "suspended" (the tap's user
    // activation may have expired), which would record pure silence. Try to resume briefly;
    // if it still isn't running, record the raw mic instead.
    if (ctx.state !== 'running') {
      await Promise.race([ctx.resume().catch(() => {}), new Promise((r) => setTimeout(r, 300))])
    }
    if (ctx.state !== 'running') { ctx.close().catch(() => {}); return { stream: raw, close: () => {}, active: false } }
    const src = ctx.createMediaStreamSource(raw)
    const sup = await createSuppressor(ctx, src)
    if (!sup.active) { ctx.close(); return { stream: raw, close: () => {}, active: false } }
    const dest = ctx.createMediaStreamDestination()
    sup.out.connect(dest)
    return { stream: dest.stream, close: () => { sup.destroy(); ctx.close().catch(() => {}) }, active: true }
  } catch {
    return { stream: raw, close: () => {}, active: false }
  }
}
