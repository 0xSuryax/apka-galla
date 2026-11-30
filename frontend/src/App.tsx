import { useCallback, useEffect, useRef, useState } from 'react'
import type { AppState, Card, Skill, Strip, TurnResult } from './api'
import { api, ApiError, bcp47, rs, setToken, speak } from './api'
import { CardView } from './Cards'
import type { CardActions } from './Cards'
import { Anim } from './Anim'
import * as I from './icons'
import { KeyNotSet } from './KeyNotSet'
import Onboarding from './Onboarding'
import Settings from './Settings'
import { noiseSuppressionEnabled, setNoiseSuppression } from './denoise'
import { useLive } from './live'
import { usePushToTalk, voiceErrorMessage } from './voice'

type Msg = { id: number; who: 'user' | 'agent' | 'system'; text: string; cards?: Card[]; meta?: string; tone?: 'error'; link?: string; done?: boolean; calls?: { name: string; args: any }[] }

let nextId = 1

export const Aurora = () => <div className="aurora" aria-hidden><i /><i /><i /></div>

export default function App() {
  const [st, setSt] = useState<AppState | null>(null)
  const [loadErr, setLoadErr] = useState('')
  const load = useCallback(async () => {
    try { setSt(await api.state()); setLoadErr('') } catch (e: any) { setLoadErr(e.message) }
  }, [])
  useEffect(() => { load() }, [load])

  return (
    <>
      <Aurora />
      {loadErr ? <div className="grid h-full place-items-center p-6"><div className="glass rounded-3xl p-6 text-center text-[15px] font-bold">Backend not reachable.<div className="mt-1 text-[13px] text-muted">Start it with <code>uvicorn app.main:app</code></div></div></div>
        : !st ? <div className="grid h-full place-items-center"><Anim name="think" className="h-16 w-32" /></div>
        : !st.onboarded ? <Onboarding st={st} onDone={load} />
        : <Home st={st} reload={load} />}
    </>
  )
}

function Home({ st, reload }: { st: AppState; reload: () => void }) {
  const shopLang = st.shop!.language
  const uiLang = shopLang === 'hi' ? 'hi-Latn' : shopLang
  const t = st.ui[uiLang] ?? st.ui['hi-Latn']
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [strip, setStrip] = useState<Strip | null | undefined>(st.strip)
  const [draftStatus, setDraftStatus] = useState<CardActions['draftStatus']>({})
  const [pending, setPending] = useState<string | null>(null)
  const [editing, setEditing] = useState<string | null>(null)
  const [failures, setFailures] = useState(0)
  const [typing, setTyping] = useState(false)
  const [typed, setTyped] = useState('')
  const [busy, setBusy] = useState(false)
  const [offline, setOffline] = useState(false)
  const [lastLang, setLastLang] = useState(uiLang)
  const ptt = usePushToTalk(bcp47(shopLang))
  // 'live' = full duplex (continuous listening + barge-in), 'ptt' = hold to talk
  const [mode, setMode] = useState<'ptt' | 'live'>(() => { if (!st.sarvam) return 'ptt'; try { return (localStorage.getItem('galla.mode') as any) || 'ptt' } catch { return 'ptt' } })
  const live = useLive({
    onTurn: (r) => { handle(r, r.transcript, true) },
    onError: (m) => push({ who: 'system', text: m, tone: 'error' }),
    onEcho: (text) => push({ who: 'system', text: `(ignored my own voice: “${text}”)` }),
  })
  const liveOn = live.status === 'listening' || live.status === 'connecting'
  const [denoiseOn, setDenoiseOn] = useState(noiseSuppressionEnabled())
  useEffect(() => { live.setContext(pending, editing) }, [pending, editing]) // eslint-disable-line
  const [skills, setSkills] = useState<Skill[]>([])
  const [settingsOpen, setSettingsOpen] = useState(false)
  const loadSkills = () => api.skills().then(setSkills).catch(() => {})
  useEffect(() => { loadSkills() }, [])
  const scroller = useRef<HTMLDivElement>(null)
  const photoInput = useRef<HTMLInputElement>(null)

  useEffect(() => { scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' }) }, [msgs, ptt.live, live.partial, busy])

  const push = (m: Omit<Msg, 'id'>) => setMsgs((xs) => [...xs, { ...m, id: nextId++ }])
  // in live mode, client-side speech goes through the interruptible live player + echo guard
  const say = (text: string, lang: string) => (liveOn ? live.speakText(text, lang) : speak(text, lang, st.sarvam))

  function metaOf(r: TurnResult) {
    const bits = [r.model, r.latency_ms != null ? `${r.latency_ms} ms` : '', r.cost_inr ? `₹${r.cost_inr.toFixed(3)}` : '']
    const tr = r.trace?.map((x) => x.tool).join(' → ')
    return [bits.filter(Boolean).join(' · '), tr].filter(Boolean).join('   ')
  }

  async function commit(draftId: string, source: 'ui-tap' | 'ui-voice', pin?: string) {
    setBusy(true)
    try {
      const r = await api.confirm(draftId, source, pin, lastLang)
      if (r.ok) {
        setDraftStatus((s) => ({ ...s, [draftId]: 'committed' }))
        setPending(null); setEditing(null)
        if (r.strip !== undefined) setStrip(r.strip)
        push({ who: 'agent', text: r.reply, done: true })
        ;(r.result?.links ?? []).forEach((l: { name: string; url: string }) => push({ who: 'system', text: l.name, link: l.url }))
      } else {
        push({ who: 'agent', text: r.reply, tone: 'error' })
      }
      say(r.reply, lastLang)
    } catch (e) { netError(e) } finally { setBusy(false) }
  }

  function netError(e: unknown) {
    const msg = e instanceof ApiError ? (e.status === 0 ? 'Network error' : `${e.status}: ${e.message}`) : String(e)
    if (e instanceof ApiError && e.status === 0) setOffline(true)
    push({ who: 'system', text: msg, tone: 'error' })
  }

  async function handle(r: TurnResult, userText?: string, serverSpoke = false) {
    setOffline(!!r.offline)
    if (r.strip !== undefined) setStrip(r.strip)
    if (userText) push({ who: 'user', text: userText })
    const lang = r.lang || uiLang
    setLastLang(lang)
    if (r.intent === 'retry') {
      const n = failures + 1
      setFailures(n)
      const text = n >= 2 ? t.suggest_type : r.reply
      push({ who: 'agent', text })
      if (n >= 2) setTyping(true)
      if (!serverSpoke || n >= 2) say(text, lang)
      return
    }
    setFailures(0)
    if (r.intent === 'confirm' && r.draft_id) { await commit(r.draft_id, 'ui-voice'); return }
    if (r.intent === 'cancelled' && pending) { setDraftStatus((s) => ({ ...s, [pending]: 'cancelled' })); setPending(null); setEditing(null) }
    if (r.intent === 'change' && r.draft_id) { setEditing(r.draft_id); setDraftStatus((s) => ({ ...s, [r.draft_id!]: 'editing' })) }
    if (r.draft_id && r.intent !== 'change') {
      if (editing) setDraftStatus((s) => ({ ...s, [editing]: 'cancelled' }))
      else if (pending && pending !== r.draft_id) {
        setDraftStatus((s) => ({ ...s, [pending]: 'cancelled' }))
        api.cancel(pending).catch(() => {})
      }
      setPending(r.draft_id); setEditing(null)
      setDraftStatus((s) => ({ ...s, [r.draft_id!]: 'pending' }))
    }
    if (r.alias_saved) push({ who: 'system', text: `“${r.alias_saved.alias}” remembered for next time` })
    // calls worth saving as a command: the action(s), not lookups / refusals / saved-command plumbing
    const saveable = (r.plan ?? []).filter((c) => !['find_item', 'find_party', 'unsupported', 'run_skill', 'save_skill', 'undo_last'].includes(c.name)).slice(-1)
    push({ who: 'agent', text: r.reply, cards: r.cards, meta: metaOf(r), tone: r.error ? 'error' : undefined,
      calls: !r.error && saveable.length && r.cards?.length ? saveable : undefined })
    if (r.cards?.some((c) => c.type === 'skill')) loadSkills()
    if (!serverSpoke) say(r.reply, lang)
  }

  async function saveCommand(calls: { name: string; args: any }[]) {
    const name = prompt('Command name (what you will say), e.g. “din band”')
    if (!name?.trim()) return
    try {
      const sk = await api.saveSkill(name.trim(), calls)
      push({ who: 'system', text: `Saved “${sk.name}”. Say it any time.` })
      loadSkills()
    } catch (e) { netError(e) }
  }

  async function deleteCommand(sk: Skill) {
    const pin = prompt(`Delete “${sk.name}”? Owner PIN:`)
    if (!pin) return
    try { await api.deleteSkill(sk.id, pin); loadSkills() } catch (e) { netError(e) }
  }

  function switchMode(m: 'ptt' | 'live') {
    if (m === mode) return
    if (mode === 'live') live.stop()
    setMode(m)
    try { localStorage.setItem('galla.mode', m) } catch { /* private mode */ }
  }

  async function sendText(text: string, direct?: any) {
    if (!text.trim() && !direct) return
    setBusy(true)
    try {
      const r = await api.turn({ text, channel: direct ? 'ui' : 'text', pending_draft_id: pending, edit_draft_id: editing, direct })
      await handle(r, direct ? undefined : text)
    } catch (e) { netError(e) } finally { setBusy(false) }
  }

  async function onMicUp() {
    if (!ptt.recording) return
    const res = await ptt.stop()
    if (res.ms < 350) { ptt.setLive(''); push({ who: 'system', text: t.hold }); return }
    const why = !st.sarvam && !res.browserText ? voiceErrorMessage(res.browserError) : null
    if (why) { ptt.setLive(''); push({ who: 'system', text: why, tone: 'error' }); setTyping(true); return }
    setBusy(true)
    try {
      let r: TurnResult
      if (st.sarvam && res.blob) {
        r = await api.voice(res.blob, pending, editing)
      } else if (st.sarvam && !res.browserText) {
        // nothing usable was recorded: same path as low confidence on the server
        r = await api.turn({ text: '', channel: 'voice', pending_draft_id: pending, edit_draft_id: editing })
      } else {
        r = await api.turn({ text: res.browserText, channel: 'voice', pending_draft_id: pending, edit_draft_id: editing,
          ...(res.browserConfidence > 0 ? { confidence: res.browserConfidence } : {}) } as any)
      }
      ptt.setLive('')
      await handle(r, r.transcript)
    } catch (e) { ptt.setLive(''); netError(e) } finally { setBusy(false) }
  }

  async function onPhoto(file: File) {
    setBusy(true)
    push({ who: 'user', text: `Photo · ${file.name}` })
    try { await handle(await api.photo(file)) }
    catch (e) {
      netError(e)
      if (e instanceof ApiError && e.status === 502 && !st.sarvam) push({ who: 'system', text: 'Key not set: photo OCR needs SARVAM_API_KEY. Tap “sample” to try the purchase flow with a sample invoice.' })
    } finally { setBusy(false) }
  }

  async function sampleOcr() {
    setBusy(true)
    try {
      const txt = await (await fetch('/samples/invoice_ocr.md')).text()
      push({ who: 'user', text: 'Photo · sample invoice' })
      await handle(await api.photoText(txt))
    } catch (e) { netError(e) } finally { setBusy(false) }
  }

  async function toggleRole() {
    if (st.role === 'owner') { setToken(null); reload(); return }
    const pin = prompt(`${t.pin}`)
    if (!pin) return
    try { const r = await api.ownerLogin(pin); setToken(r.token); reload() } catch { alert('Wrong PIN') }
  }

  const actions: CardActions = {
    t, pendingDraftId: pending, draftStatus,
    onConfirm: (id, pin) => commit(id, 'ui-tap', pin),
    onChange: (id) => { setEditing(id); setDraftStatus((s) => ({ ...s, [id]: 'editing' })); push({ who: 'agent', text: t.change + '?' }); setTyping(true) },
    onCancel: async (id) => { await api.cancel(id).catch(() => {}); setDraftStatus((s) => ({ ...s, [id]: 'cancelled' })); if (pending === id) setPending(null); setEditing(null) },
    onChoose: async (cid, id) => { setBusy(true); try { await handle(await api.choose(cid, id)) } catch (e) { netError(e) } finally { setBusy(false) } },
  }

  const nudgeIcon = (k: string) => (k === 'low_stock' ? <I.TrendDown className="h-4 w-4" /> : k === 'near_expiry' ? <I.Clock className="h-4 w-4" /> : <I.Book className="h-4 w-4" />)
  const empty = msgs.length === 0

  return (
    <div className="mx-auto flex h-full max-w-md flex-col">
      {settingsOpen && <Settings st={st} t={t} onClose={() => setSettingsOpen(false)} onSaved={() => { setSettingsOpen(false); reload() }} />}
      {/* header slab */}
      <header className="slab shrink-0 rounded-b-[28px] px-4 pb-4 pt-[max(env(safe-area-inset-top),14px)]">
        <div className="flex items-center justify-between">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border-2 border-ink bg-neon text-ink shadow-[2px_2px_0_#111]"><I.Mic className="h-4 w-4" /></span>
            <button onClick={() => (st.role === 'owner' ? setSettingsOpen(true) : push({ who: 'system', text: t.role }))}
              className="flex min-w-0 items-center gap-1.5 text-left" aria-label="Shop settings">
              <span className="display truncate text-[24px] leading-none">{st.shop!.name}</span>
              <I.Pencil className="h-3.5 w-3.5 shrink-0 opacity-70" />
            </button>
          </div>
          <button onClick={toggleRole} className="chip press flex items-center gap-1.5 bg-paper px-3 py-1 text-[12px] font-bold text-ink shadow-[2px_2px_0_#111]">
            {st.role === 'owner' ? <I.Shield className="h-3.5 w-3.5" /> : <I.User className="h-3.5 w-3.5" />}{st.role === 'owner' ? 'Owner' : 'Helper'}
          </button>
        </div>
        {strip && (
          <div className="mt-4 grid grid-cols-3 gap-2">
            {([[t.sales, strip.sales_paise, false], [t.cash, strip.cash_paise, false], [t.udhaar, strip.udhaar_paise, true]] as const).map(([l, v, hot]) => (
              <div key={String(l)} className={`rounded-2xl border-2 border-ink px-2.5 py-2 shadow-[3px_3px_0_#111] ${hot ? 'bg-neon text-ink' : 'bg-paper text-ink'}`}>
                <div className="truncate text-[10px] font-bold uppercase tracking-wider opacity-70">{l}</div>
                <div className="display tnum mt-0.5 text-[24px] leading-none">{rs(v as number)}</div>
              </div>
            ))}
          </div>
        )}
        {offline && <div className="chip mt-3 bg-bad px-3 py-1 text-center text-[12px] font-bold text-white">{t.offline}</div>}
        {!st.sarvam && <KeyNotSet className="mt-3" />}
      </header>

      {/* conversation */}
      <main ref={scroller} className="flex-1 space-y-5 overflow-y-auto px-4 pb-5 pt-5">
        {empty && (
          <div className="rise pt-6">
            <div className="display text-[46px] leading-[0.95]">Don’t type,<br /><em className="text-blue">just bolo.</em></div>
            <div className="mt-3 max-w-[30ch] text-[15px] font-medium text-muted">Hold the blue button and speak your bill, payment or question.</div>
            <Ribbon />
            {skills.length > 0 && (
              <div className="mt-5">
                <div className="mb-1.5 text-[11px] font-extrabold uppercase tracking-wider text-muted">Your commands</div>
                <div className="flex flex-wrap gap-2">
                  {skills.map((sk) => (
                    <span key={sk.id} className="chip flex items-center overflow-hidden bg-lilac text-[13px] font-bold shadow-[2px_2px_0_#111]">
                      <button onClick={() => sendText('', { name: 'run_skill', args: { name: sk.name } })} className="py-1 pl-3 pr-2">▶ {sk.name}</button>
                      {st.role === 'owner' && <button onClick={() => deleteCommand(sk)} aria-label={`Delete ${sk.name}`} className="border-l-2 border-ink px-1.5 py-1"><I.X className="h-3 w-3" /></button>}
                    </span>
                  ))}
                </div>
              </div>
            )}
            {(st.nudges?.length ?? 0) > 0 && (
              <div className="mt-5 space-y-3">
                {st.nudges!.map((n, i) => (
                  <button key={i} onClick={() => sendText('', n.call)} style={{ animationDelay: `${i * 60}ms` }}
                    className="glass press rise flex w-full items-center gap-3 rounded-2xl p-3 text-left">
                    <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl border-2 border-ink ${['bg-neon', 'bg-lilac', 'bg-blue text-white'][i % 3]}`}>{nudgeIcon(n.kind)}</span>
                    <span className="min-w-0 flex-1"><span className="block truncate text-[15px] font-bold">{n.title}</span><span className="block truncate text-[12.5px] text-muted">{n.detail}</span></span>
                    <I.Chevron className="h-5 w-5" />
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {msgs.map((m) => (
          <div key={m.id} className="rise">
            {m.who === 'user' && <div className="flex justify-end"><div className="glass-dark max-w-[85%] rounded-2xl rounded-br-sm px-4 py-2.5 text-[16px] font-medium">{m.text}</div></div>}
            {m.who === 'system' && (
              <div className={`text-center text-[12px] ${m.tone === 'error' ? 'text-bad' : 'text-faint'}`}>
                {m.link ? <a className="font-medium text-accent underline-offset-2 hover:underline" href={m.link} target="_blank" rel="noreferrer">WhatsApp · {m.text}</a> : m.text}
              </div>
            )}
            {m.who === 'agent' && (
              <div className="space-y-2.5">
                {m.text && (
                  <div className="flex items-start gap-2.5">
                    {m.done ? <Anim name="check" loop={false} className="-m-2 h-10 w-10 shrink-0" />
                      : <span className="orb dot relative mt-1 h-4 w-4 shrink-0" />}
                    <div className={`text-[19px] font-bold leading-snug tracking-tight ${m.tone === 'error' ? 'text-bad' : ''}`}>{m.text}</div>
                  </div>
                )}
                {m.cards?.map((c, i) => <CardView key={i} c={c} a={actions} />)}
                <div className="flex items-center gap-2">
                  {m.meta && <div className="min-w-0 flex-1 truncate pl-0.5 font-mono text-[10px] text-faint">{m.meta}</div>}
                  {m.calls && st.role === 'owner' && (
                    <button onClick={() => saveCommand(m.calls!)} className="chip press shrink-0 bg-white px-2 py-0.5 text-[10.5px] font-extrabold shadow-[2px_2px_0_#111]">＋ Save as command</button>
                  )}
                </div>
              </div>
            )}
          </div>
        ))}
        {live.partial && <div className="flex justify-end"><div className="max-w-[85%] px-1 py-1 text-right text-[18px] font-bold leading-relaxed"><span className="shimmer">{live.partial}</span></div></div>}
        {ptt.live && <div className="flex justify-end"><div className="max-w-[85%] px-1 py-1 text-right text-[18px] font-bold leading-relaxed"><span className="shimmer">{ptt.live}</span></div></div>}
        {busy && <Anim name="think" className="-ml-2 h-12 w-24" />}
      </main>

      {/* dock */}
      <footer className="shrink-0 px-3 pb-[max(env(safe-area-inset-bottom),12px)]">
        {editing && <div className="chip mx-auto mb-2 w-fit bg-neon px-3 py-1 text-center text-[12.5px] font-bold text-ink">{t.change} · “teen Crocin”, “Dolo hatao”, “cash”</div>}
        {typing && (
          <form onSubmit={(e) => { e.preventDefault(); const v = typed; setTyped(''); sendText(v) }} className="glass rise mb-3 flex items-center gap-2 rounded-full py-1.5 pl-4 pr-1.5">
            <input autoFocus value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="do Crocin, ek Dolo 650…"
              className="min-w-0 flex-1 bg-transparent text-[17px] font-medium outline-none placeholder:text-faint" />
            <button aria-label={t.send} disabled={!typed.trim()} className="btn-blue grid h-10 w-10 place-items-center rounded-full !shadow-[2px_2px_0_#111]"><I.Send className="h-4 w-4" /></button>
          </form>
        )}
        {(
          <div className="mb-2 flex justify-center">
            <div className="chip flex overflow-hidden bg-white text-[11px] font-extrabold uppercase tracking-wider shadow-[2px_2px_0_#111]">
              {(['ptt', 'live'] as const).map((m) => (
                <button key={m} onClick={() => (m === 'live' && !st.sarvam ? push({ who: 'system', text: 'Key not set: Live mode needs SARVAM_API_KEY (see .env.example).', tone: 'error' }) : switchMode(m))}
                  className={`px-3.5 py-1 ${mode === m ? (m === 'live' ? 'bg-blue text-white' : 'bg-ink text-paper') : ''} ${m === 'live' && !st.sarvam ? 'text-faint line-through decoration-2' : ''}`}>
                  {m === 'ptt' ? 'Hold to talk' : 'Live · full duplex'}
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="glass-strong flex items-center justify-between rounded-[28px] px-3 py-3">
          <button onClick={() => setTyping((v) => !v)} aria-label={t.type}
            className={`press flex h-14 w-16 flex-col items-center justify-center gap-0.5 rounded-2xl border-2 border-ink text-[11px] font-bold shadow-[3px_3px_0_#111] ${typing ? 'bg-neon' : 'bg-white'}`}>
            <I.Keyboard className="h-5 w-5" />{t.type}
          </button>
          {mode === 'live' ? (
            <div className="flex flex-col items-center">
              <button onClick={() => (liveOn ? live.stop() : live.start({ pending, editing }))} aria-label="Live conversation"
                className={`orb mic no-callout relative grid h-[78px] w-[150px] place-items-center overflow-hidden rounded-full text-white ${live.userSpeaking ? 'live' : ''} ${liveOn ? '' : '!bg-ink'}`}>
                {live.status === 'connecting' ? <Anim name="think" className="h-12 w-24" />
                  : live.userSpeaking ? <Anim name="wave" className="absolute inset-0 h-full w-full scale-[1.04]" />
                  : liveOn ? <span className="flex items-center gap-2"><span className="h-3 w-3 animate-pulse rounded-full border-2 border-ink bg-neon" /><span className="text-[15px] font-extrabold uppercase tracking-wide">{live.assistantSpeaking ? 'Speaking' : 'Live'}</span></span>
                  : <span className="flex items-center gap-2"><I.Mic className="h-7 w-7" /><span className="text-[15px] font-extrabold uppercase tracking-wide">Start</span></span>}
              </button>
              <span className="mt-2 text-[11px] font-bold uppercase tracking-wider text-muted">
                {!liveOn ? 'Tap to start talking' : live.userSpeaking ? t.listening : live.assistantSpeaking ? 'Bolo to interrupt' : 'Bolo anytime · tap to stop'}
              </span>
            </div>
          ) : (
          <div className="flex flex-col items-center">
            <button
              onPointerDown={(e) => { e.preventDefault(); try { (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId) } catch { /* not capturable */ }; ptt.start() }}
              onPointerUp={onMicUp} onPointerCancel={onMicUp} onContextMenu={(e) => e.preventDefault()} disabled={busy}
              aria-label={t.hold}
              className={`orb mic no-callout relative grid h-[78px] w-[150px] place-items-center overflow-hidden rounded-full text-white disabled:opacity-60 ${ptt.recording ? 'live' : ''}`}>
              {ptt.recording
                ? <Anim name="wave" className="absolute inset-0 h-full w-full scale-[1.04]" />
                : <span className="flex items-center gap-2"><I.Mic className="h-7 w-7" /><span className="text-[15px] font-extrabold uppercase tracking-wide">Bolo</span></span>}
            </button>
            <span className="mt-2 text-[11px] font-bold uppercase tracking-wider text-muted">{ptt.recording ? t.listening : t.hold}</span>
          </div>
          )}
          <div className="flex w-16 flex-col items-center gap-1">
            <button onClick={() => photoInput.current?.click()} aria-label={t.photo}
              className="press flex h-14 w-16 flex-col items-center justify-center gap-0.5 rounded-2xl border-2 border-ink bg-lilac text-[11px] font-bold shadow-[3px_3px_0_#111]">
              <I.Camera className="h-5 w-5" />{t.photo}
            </button>
            <button onClick={sampleOcr} className="text-[10px] font-bold uppercase text-faint underline">sample</button>
          </div>
          <input ref={photoInput} type="file" accept="image/*,application/pdf" capture="environment" className="hidden"
            onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) onPhoto(f) }} />
        </div>
        <div className="mt-2 flex items-center justify-center gap-2 text-[9.5px] font-bold uppercase tracking-wider text-faint"><Anim name="idle" className="h-3 w-9 opacity-60" />
          <button onClick={() => { const v = !denoiseOn; setNoiseSuppression(v); setDenoiseOn(v); if (liveOn) { live.stop(); push({ who: 'system', text: `Noise filter ${v ? 'on' : 'off'} — tap Start again` }) } }}
            title="RNNoise background-noise suppression, runs on this device"
            className={`chip px-2 py-0.5 text-[9.5px] ${denoiseOn ? 'bg-neon text-ink' : 'bg-white text-faint'}`}>
            Noise filter {denoiseOn ? (liveOn && !live.denoise ? 'on*' : 'on') : 'off'}
          </button>
          {st.llm ? `${st.llm}` : 'local parser'} · {st.sarvam ? 'Sarvam' : 'browser voice'} · local data
        </div>
      </footer>
    </div>
  )
}

// Wispr-style curved ribbon of example phrases, scrolling along a path.
const PHRASES = 'Sharma ji ka bill · do Crocin · ek Dolo 650 · udhaar mein · आज की बिक्री? · ரெண்டு Crocin · Gupta ji ne 500 jama kiye · ಇಂದಿನ ಮಾರಾಟ · Kya khatam hone wala hai? · '
function Ribbon() {
  return (
    <div className="pointer-events-none relative -mx-4 mt-4 h-[78px] overflow-hidden" aria-hidden>
      <svg viewBox="0 0 400 78" preserveAspectRatio="none" className="absolute inset-0 h-full w-full">
        <defs><path id="rib" d="M-40 58 C 80 6, 200 74, 300 30 S 420 20, 460 26" /></defs>
        <use href="#rib" stroke="#111" strokeWidth="26" fill="none" strokeLinecap="round" />
        <text fontSize="12.5" fontWeight="700" fill="#c8ff2e" dy="4.5" style={{ fontFamily: 'Figtree, sans-serif' }}>
          <textPath href="#rib">
            {PHRASES.repeat(3)}
            <animate attributeName="startOffset" from="0%" to="-100%" dur="40s" repeatCount="indefinite" />
          </textPath>
        </text>
      </svg>
    </div>
  )
}

