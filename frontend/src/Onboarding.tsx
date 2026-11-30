import { useEffect, useState } from 'react'
import type { AppState } from './api'
import { api, bcp47, setToken, speak } from './api'
import { KeyNotSet } from './KeyNotSet'
import { Anim } from './Anim'
import * as I from './icons'
import { usePushToTalk, voiceErrorMessage } from './voice'

const SHOP_TYPES = [
  { id: 'kirana', words: ['kirana', 'kirāna', 'किराना', 'grocery', 'general', 'मळिகை', 'மளிகை', 'కిరాణా', 'মুদি', 'किराणा', 'કરિયાણા', 'ದಿನಸಿ', 'dinasi', 'mudi'] },
  { id: 'chemist', words: ['medical', 'chemist', 'pharmacy', 'dawai', 'दवाई', 'मेडिकल', 'மருந்து', 'మెడికల్', 'ওষুধ', 'ઔષધ', 'મેડિકલ', 'ಔಷಧ', 'ಮೆಡಿಕಲ್'] },
  { id: 'wholesale', words: ['wholesale', 'होलसेल', 'thok', 'थोक', 'மொத்த', 'హోల్‌సేల్', 'পাইকারি', 'घाऊक', 'હોલસેલ', 'ಸಗಟು'] },
  { id: 'restaurant', words: ['restaurant', 'hotel', 'dhaba', 'रेस्टोरेंट', 'होटल', 'உணவகம்', 'ஹோட்டல்', 'హోటల్', 'রেস্টুরেন্ট', 'हॉटेल', 'હોટલ', 'ಹೋಟೆಲ್'] },
]
const LANG_WORDS: Record<string, string[]> = {
  // native name, romanised, and the name as a Hindi recogniser writes it (Devanagari)
  hi: ['hindi', 'हिंदी', 'हिन्दी'],
  ta: ['tamil', 'தமிழ்', 'तमिल'],
  te: ['telugu', 'తెలుగు', 'तेलुगु', 'तेलगू'],
  bn: ['bengali', 'bangla', 'বাংলা', 'बंगाली', 'बांग्ला', 'बंगला'],
  mr: ['marathi', 'मराठी'],
  gu: ['gujarati', 'ગુજરાતી', 'गुजराती'],
  kn: ['kannada', 'ಕನ್ನಡ', 'कन्नड़', 'कन्नड'],
}

type Step = 'lang' | 'name' | 'type' | 'gstin' | 'pin' | 'data'

export default function Onboarding({ st, onDone }: { st: AppState; onDone: () => void }) {
  const [lang, setLang] = useState('hi')
  const [step, setStep] = useState<Step>('lang')
  const [name, setName] = useState('')
  const [type, setType] = useState('')
  const [category, setCategory] = useState('')            // custom shop type, in the owner's words
  type Starter = { name: string; price: number; unit: string; gst_rate: number; on: boolean }
  const [starter, setStarter] = useState<Starter[] | null>(null)
  const [gstin, setGstin] = useState('')
  const [pin, setPin] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [importMsg, setImportMsg] = useState('')
  const uiKey = lang === 'hi' ? 'hi' : lang
  const t = st.ui[uiKey] ?? st.ui['hi-Latn']
  const ptt = usePushToTalk(bcp47(lang))

  const prompts: Record<Step, string> = { lang: t.ask_lang, name: t.ask_name, type: t.ask_type, gstin: t.ask_gstin, pin: t.ask_pin, data: t.ask_import }
  useEffect(() => { if (step !== 'lang') speak(prompts[step], lang, st.sarvam) }, [step]) // eslint-disable-line

  async function heard(): Promise<{ text: string; language?: string; error?: string | null }> {
    const r = await ptt.stop()
    if (st.sarvam && r.blob) {
      try { const s = await api.stt(r.blob); if (s.transcript) return { text: s.transcript, language: s.language } } catch { /* fall back */ }
    }
    return { text: r.browserText, error: r.browserError }
  }

  const [heardMsg, setHeardMsg] = useState('')
  const [listening, setListening] = useState(false)  // transcribing after release

  // Advance a moment after filling, so the user sees (and hears) what was understood.
  const advance = (next: Step, said?: string) => {
    if (said) speak(said, lang, st.sarvam)
    setTimeout(() => setStep(next), 900)
  }

  async function onVoice() {
    if (!ptt.recording) return
    setListening(true)
    let text = '', language: string | undefined, error: string | null | undefined
    try { ({ text, language, error } = await heard()) } finally { setListening(false) }
    text = text.trim()
    ptt.setLive('')
    const repeat = st.ui[lang === 'hi' ? 'hi' : lang]?.repeat ?? 'Dobara boliye.'
    if (!text) {
      const why = !st.sarvam ? voiceErrorMessage(error ?? null) : null
      setHeardMsg(why ?? repeat)
      if (!why) speak(repeat, lang, st.sarvam)
      return
    }
    setHeardMsg(`“${text}”`)
    const low = text.toLowerCase()
    const SKIP = ['nahi', 'nahin', 'no', 'skip', 'nahi hai', 'नहीं', 'illa', 'ఇల్ల', 'లేదు', 'না', 'नाही', 'ના', 'ಇಲ್ಲ', 'இல்லை']
    if (step === 'lang') {
      const hit = Object.entries(LANG_WORDS).find(([, ws]) => ws.some((w) => low.includes(w.toLowerCase())))?.[0]
      const l = hit ?? (language && language in st.languages ? language : null)
      if (l) { setLang(l); setHeardMsg(st.languages[l]); advance('name') }
      else { setHeardMsg(repeat); speak(repeat, lang, st.sarvam) }
    } else if (step === 'name') {
      const nm = text.replace(/[।.?!,]+$/g, '').replace(/^(मेरी दुकान का नाम|दुकान का नाम|meri dukaan ka naam|dukaan ka naam|naam)\s*(है|hai)?\s*/i, '').replace(/\s*(है|hai)$/i, '').trim()
      setName(nm)                       // filled; user checks/edits, then taps Next
      speak(nm, lang, st.sarvam)
    } else if (step === 'type') {
      const hit = SHOP_TYPES.find((s) => s.words.some((w) => low.includes(w.toLowerCase())))
      if (hit) { setType(hit.id); setCategory(''); setHeardMsg(t[hit.id]); speak(t[hit.id], lang, st.sarvam) }
      else {
        // any other kind of shop: keep the owner's own words as the category (editable below)
        const cat = text.replace(/[।.?!]+$/, '').replace(/^(meri|मेरी|hamari|हमारी)\s+/i, '').replace(/\s*(hai|है)$/i, '').trim()
        setType('general'); setCategory(cat); setHeardMsg(`“${cat}”`); speak(cat, lang, st.sarvam)
      }
    } else if (step === 'gstin') {
      if (SKIP.some((w) => low === w || low.startsWith(w + ' ') || (w.length > 3 && low.includes(w)))) { setGstin(''); setHeardMsg('—'); return }
      const g = text.replace(/[^0-9a-zA-Z]/g, '').toUpperCase().slice(0, 15)
      setGstin(g)
      // filled; a 15-character check is shown under the field
    }
  }

  async function finish(sample: boolean, file?: File) {
    setBusy(true); setErr('')
    try {
      const items = starter?.filter((x) => x.on && x.name.trim() && x.price > 0).map(({ on: _on, ...x }) => x)
      const r = await api.onboard({ language: lang, name: name.trim(), shop_type: type, category: type === 'general' ? category.trim() : undefined,
        gstin: gstin || undefined, pin, sample, items: items?.length ? items : undefined })
      setToken(r.token)
      if (file) {
        const s = await api.importFile(file)
        setImportMsg(`Imported ${s.items} items · ${s.parties} parties · ${s.balances} balances`)
        await new Promise((res) => setTimeout(res, 1200))
      }
      onDone()
    } catch (e: any) { setErr(String(e.message ?? e)) } finally { setBusy(false) }
  }

  async function demo() {
    setBusy(true)
    try { const r = await api.demo(); setToken(r.token); onDone() } finally { setBusy(false) }
  }

  const STEPS: Step[] = ['lang', 'name', 'type', 'gstin', 'pin', 'data']
  const idx = STEPS.indexOf(step)
  const typeIcon: Record<string, React.ReactNode> = { kirana: <I.Store className="h-6 w-6" />, chemist: <I.Pill className="h-6 w-6" />, wholesale: <I.Truck className="h-6 w-6" />, restaurant: <I.Bowl className="h-6 w-6" /> }

  const mic = (
    <div className="mt-6 flex flex-col items-center">
      <button
        onPointerDown={(e) => { e.preventDefault(); try { (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId) } catch { /* not capturable */ }; setHeardMsg(''); ptt.start() }}
        onPointerUp={onVoice} onPointerCancel={onVoice} onContextMenu={(e) => e.preventDefault()} disabled={listening}
        className={`orb mic no-callout relative grid h-[68px] w-[130px] place-items-center overflow-hidden rounded-full text-white ${ptt.recording ? 'live' : ''}`}
        aria-label={t.hold}>{ptt.recording ? <Anim name="wave" className="absolute inset-0 h-full w-full" /> : <span className="flex items-center gap-2"><I.Mic className="h-6 w-6" /><span className="text-[14px] font-extrabold uppercase">Bolo</span></span>}</button>
      <span className="mt-2 text-[11px] font-bold uppercase tracking-wider text-muted">{ptt.recording ? t.listening : listening ? '…' : t.hold}</span>
      {listening && <Anim name="think" className="mt-1 h-10 w-20" />}
      {heardMsg && !ptt.recording && !listening && <div className="rise mt-3 max-w-[320px] rounded-2xl border-2 border-ink bg-neon px-3 py-1.5 text-center text-[14px] font-bold">{heardMsg}</div>}
    </div>
  )
  const Primary = ({ disabled, onClick, children }: { disabled?: boolean; onClick: () => void; children: React.ReactNode }) => (
    <button disabled={disabled} onClick={onClick} className="btn-blue mt-6 w-full rounded-full py-4 text-[16px] font-extrabold uppercase tracking-wide">{children}</button>
  )
  const field = 'glass w-full rounded-2xl px-4 py-4 text-[20px] font-semibold outline-none placeholder:text-faint focus:bg-neon/30'

  return (
    <div className="mx-auto flex min-h-full max-w-md flex-col px-5 pb-8 pt-[max(env(safe-area-inset-top),20px)]">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2"><span className="grid h-8 w-8 place-items-center rounded-lg border-2 border-ink bg-neon shadow-[2px_2px_0_#111]"><I.Mic className="h-4 w-4" /></span><span className="display text-[24px] leading-none">Aapka <em>Galla</em></span></div>
        <div className="flex gap-1">{STEPS.map((s, i) => <span key={s} className={`h-2.5 rounded-full border-2 border-ink transition-all ${i < idx ? 'w-3 bg-blue' : i === idx ? 'w-7 bg-neon' : 'w-3 bg-paper'}`} />)}</div>
      </div>

      {!st.sarvam && step === 'lang' && <KeyNotSet className="mt-5" />}
      <h1 key={step} className="display rise mb-7 mt-10 text-[42px] leading-[1.02]">{prompts[step]}</h1>

      {step === 'lang' && (
        <>
          <div className="grid grid-cols-2 gap-2.5">
            {Object.entries(st.languages).map(([k, v], i) => (
              <button key={k} onClick={() => { setLang(k); setStep('name') }} style={{ animationDelay: `${i * 40}ms` }}
                className={`glass press rise rounded-2xl py-5 text-[22px] font-extrabold ${i === 0 ? '!bg-blue text-white' : i === 3 ? '!bg-neon' : i === 5 ? '!bg-lilac' : ''}`}>{v}</button>
            ))}
          </div>
          {mic}
          <button onClick={demo} disabled={busy} className="chip press mx-auto mt-8 block bg-neon px-4 py-2 text-[13px] font-extrabold shadow-[3px_3px_0_#111]">Try the demo shop · PIN 1234</button>
        </>
      )}

      {step === 'name' && (
        <>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Shree Ram Medical" className={field} />
          {mic}
          <Primary disabled={!name.trim()} onClick={() => setStep('type')}>{t.skip}</Primary>
        </>
      )}

      {step === 'type' && (
        <>
          <div className="grid grid-cols-2 gap-2.5">
            {SHOP_TYPES.map((s) => (
              <button key={s.id} onClick={() => { setType(s.id); setCategory('') }}
                className={`glass press flex flex-col items-start gap-6 rounded-2xl p-4 text-left ${type === s.id ? '!bg-neon' : ''}`}>
                <span className="grid h-11 w-11 place-items-center rounded-xl border-2 border-ink bg-blue text-white">{typeIcon[s.id]}</span>
                <span className="text-[18px] font-extrabold">{t[s.id]}</span>
              </button>
            ))}
            <button onClick={() => setType('general')}
              className={`glass press col-span-2 flex items-center gap-3 rounded-2xl p-4 text-left ${type === 'general' ? '!bg-neon' : ''}`}>
              <span className="grid h-11 w-11 place-items-center rounded-xl border-2 border-ink bg-lilac"><I.Spark className="h-5 w-5" /></span>
              <span className="text-[18px] font-extrabold">{t.other}</span>
            </button>
          </div>
          {type === 'general' && (
            <input autoFocus value={category} onChange={(e) => setCategory(e.target.value.slice(0, 60))}
              placeholder={t.other_hint} className={`${field} mt-3 text-[17px]`} />
          )}
          {mic}
          <Primary disabled={!type || (type === 'general' && category.trim().length < 2)} onClick={() => setStep('gstin')}>{t.skip}</Primary>
        </>
      )}

      {step === 'gstin' && (
        <>
          <input value={gstin} onChange={(e) => setGstin(e.target.value.toUpperCase().replace(/[^0-9A-Z]/g, '').slice(0, 15))}
            placeholder="27ABCDE1234F1Z5" className={`${field} text-center font-mono tracking-wider`} />
          {gstin && gstin.length !== 15 && <div className="mt-2 text-center text-[13px] text-bad">GSTIN has 15 characters</div>}
          {mic}
          <Primary disabled={!!gstin && gstin.length !== 15} onClick={() => setStep('pin')}>{gstin ? t.skip : `${t.skip} · no GSTIN`}</Primary>
        </>
      )}

      {step === 'pin' && (
        <>
          <div className="mb-6 flex justify-center gap-3">
            {[0, 1, 2, 3].map((i) => <span key={i} className={`h-5 w-5 rounded-md border-2 border-ink transition ${i < pin.length ? 'bg-blue' : 'bg-paper'}`} />)}
          </div>
          <div className="grid grid-cols-3 gap-2.5">
            {['1', '2', '3', '4', '5', '6', '7', '8', '9', '⌫', '0', '✓'].map((k) => (
              <button key={k} onClick={() => {
                if (k === '⌫') setPin(pin.slice(0, -1))
                else if (k === '✓') { if (pin.length === 4) setStep('data') }
                else if (pin.length < 4) setPin(pin + k)
              }} className={`tnum glass press rounded-2xl py-4 text-[26px] font-extrabold ${k === '✓' ? (pin.length === 4 ? '!bg-blue text-white' : 'opacity-40') : k === '⌫' ? '!bg-lilac' : ''}`}>
                {k === '✓' ? <I.Check className="mx-auto h-6 w-6" /> : k === '⌫' ? <I.Back className="mx-auto h-6 w-6" /> : k}
              </button>
            ))}
          </div>
        </>
      )}

      {step === 'data' && (
        <div className="space-y-2.5">
          {type !== 'general' ? (
            <button disabled={busy} onClick={() => finish(true)} className="glass press flex w-full items-center gap-3 rounded-2xl p-4 text-left">
              <span className="grid h-11 w-11 place-items-center rounded-xl border-2 border-ink bg-neon"><I.Spark className="h-5 w-5" /></span>
              <span><span className="block text-[17px] font-extrabold">{t.sample}</span><span className="block text-[13px] text-muted">50 items, parties and a week of sales</span></span>
            </button>
          ) : starter ? (
            <div className="glass rounded-2xl p-3">
              <div className="mb-1 text-[15px] font-extrabold">{t.suggest} · {category}</div>
              <div className="mb-2 text-[12px] font-bold text-bad">{t.estimates}</div>
              <div className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
                {starter.map((x, i) => (
                  <div key={i} className={`flex items-center gap-2 ${x.on ? '' : 'opacity-40'}`}>
                    <input type="checkbox" checked={x.on} onChange={() => setStarter(starter.map((y, j) => (j === i ? { ...y, on: !y.on } : y)))} className="h-5 w-5 accent-[#0041CA]" />
                    <input value={x.name} onChange={(e) => setStarter(starter.map((y, j) => (j === i ? { ...y, name: e.target.value } : y)))}
                      className="min-w-0 flex-1 rounded-lg border-2 border-ink/20 bg-white px-2 py-1 text-[14px] font-semibold" />
                    <span className="text-[13px] font-bold">₹</span>
                    <input inputMode="decimal" value={x.price} onChange={(e) => setStarter(starter.map((y, j) => (j === i ? { ...y, price: Number(e.target.value.replace(/[^\d.]/g, '')) || 0 } : y)))}
                      className="tnum w-20 rounded-lg border-2 border-ink/20 bg-white px-2 py-1 text-right text-[14px] font-semibold" />
                  </div>
                ))}
              </div>
              <button disabled={busy} onClick={() => finish(false)} className="btn-blue mt-3 w-full rounded-full py-3.5 text-[15px] font-extrabold uppercase">
                {t.start} · {starter.filter((x) => x.on).length}
              </button>
            </div>
          ) : (
            <button disabled={busy || !st.llm} onClick={async () => {
              setBusy(true); setErr('')
              try { const r = await api.starterItems(category, lang); setStarter(r.items.map((x) => ({ ...x, on: true }))) }
              catch (e: any) { setErr(String(e.message ?? e)) } finally { setBusy(false) }
            }} className="glass press flex w-full items-center gap-3 rounded-2xl p-4 text-left disabled:opacity-50">
              <span className="grid h-11 w-11 place-items-center rounded-xl border-2 border-ink bg-neon"><I.Spark className="h-5 w-5" /></span>
              <span><span className="block text-[17px] font-extrabold">{t.suggest}</span>
                <span className="block text-[13px] text-muted">{st.llm ? `~20 items for “${category}” · ${t.estimates}` : 'Key not set: needs SARVAM_API_KEY'}</span></span>
            </button>
          )}
          <label className="glass press flex w-full cursor-pointer items-center gap-3 rounded-2xl p-4">
            <span className="grid h-11 w-11 place-items-center rounded-xl border-2 border-ink bg-blue text-white"><I.Upload className="h-5 w-5" /></span>
            <span><span className="block text-[17px] font-extrabold">{t.upload}</span><span className="block text-[13px] text-muted">MARG, Tally or Excel · CSV / XLSX</span></span>
            <input type="file" accept=".csv,.xlsx,.xlsm,.txt" className="hidden" onChange={(e) => e.target.files?.[0] && finish(false, e.target.files[0])} />
          </label>
          {type === 'general' && !starter && (
            <button disabled={busy} onClick={() => finish(false)} className="glass press flex w-full items-center gap-3 rounded-2xl p-4 text-left">
              <span className="grid h-11 w-11 place-items-center rounded-xl border-2 border-ink bg-paper"><I.Box className="h-5 w-5" /></span>
              <span><span className="block text-[17px] font-extrabold">{t.empty}</span><span className="block text-[13px] text-muted">Add items later by voice: “Dettol chalis rupaye ka add karo”</span></span>
            </button>
          )}
          {importMsg && <div className="pt-2 text-center text-[14px] font-medium text-good">{importMsg}</div>}
          {busy && <div className="flex justify-center pt-3"><Anim name="think" className="h-14 w-28" /></div>}
        </div>
      )}

      {ptt.recording && ptt.live && <div className="rise mt-5 text-center text-[17px]"><span className="shimmer">“{ptt.live}”</span></div>}
      {err && <div className="mt-4 text-center text-[13px] text-bad">{err}</div>}
      {step !== 'lang' && (
        <button onClick={() => setStep(STEPS[Math.max(0, idx - 1)])} className="mt-auto flex items-center gap-1 pt-10 text-[14px] font-extrabold uppercase tracking-wide">
          <I.Back className="h-4 w-4" /> Back
        </button>
      )}
    </div>
  )
}
