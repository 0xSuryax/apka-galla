// Shop settings: edit what onboarding collected (owner only).
import { useState } from 'react'
import type { AppState } from './api'
import { api, setToken } from './api'
import * as I from './icons'

const TYPES = ['kirana', 'chemist', 'wholesale', 'restaurant', 'general'] as const

export default function Settings({ st, t, onClose, onSaved }: { st: AppState; t: Record<string, string>; onClose: () => void; onSaved: () => void }) {
  const shop = st.shop!
  const [name, setName] = useState(shop.name)
  const [language, setLanguage] = useState(shop.language)
  const [type, setType] = useState(shop.shop_type)
  const [gstin, setGstin] = useState(shop.gstin ?? '')
  const [category, setCategory] = useState(shop.category ?? '')
  const [oldPin, setOldPin] = useState('')
  const [newPin, setNewPin] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const gstOk = !gstin || gstin.length === 15

  async function save() {
    setBusy(true); setMsg('')
    try {
      await api.updateShop({ name: name.trim(), language, shop_type: type, gstin, ...(type === 'general' ? { category: category.trim() } : {}) })
      if (oldPin || newPin) {
        const r = await api.changePin(oldPin, newPin)
        setToken(r.token)
      }
      onSaved()
    } catch (e: any) { setMsg(String(e.message ?? e)) } finally { setBusy(false) }
  }

  const label = 'mb-1.5 block text-[11px] font-extrabold uppercase tracking-wider text-muted'
  const field = 'glass w-full rounded-2xl px-4 py-3 text-[17px] font-semibold outline-none focus:bg-neon/30'
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink/40 sm:items-center" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()} className="rise max-h-[92vh] w-full max-w-md overflow-y-auto rounded-t-[28px] border-2 border-ink bg-paper p-5 shadow-[0_-4px_0_#111] sm:rounded-[28px]">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="display text-[32px] leading-none">Shop <em className="text-blue">settings</em></h2>
          <button onClick={onClose} aria-label="Close" className="btn-paper grid h-10 w-10 place-items-center rounded-full"><I.X className="h-5 w-5" /></button>
        </div>

        <label className={label}>{t.ask_name}</label>
        <input value={name} onChange={(e) => setName(e.target.value)} className={field} />

        <label className={`${label} mt-4`}>{t.ask_lang}</label>
        <div className="grid grid-cols-4 gap-2">
          {Object.entries(st.languages).map(([k, v]) => (
            <button key={k} onClick={() => setLanguage(k)} className={`glass press rounded-xl py-2 text-[15px] font-bold ${language === k ? '!bg-blue text-white' : ''}`}>{v}</button>
          ))}
        </div>

        <label className={`${label} mt-4`}>{t.ask_type}</label>
        <div className="grid grid-cols-2 gap-2">
          {TYPES.map((k) => (
            <button key={k} onClick={() => setType(k)} className={`glass press rounded-xl py-2.5 text-[15px] font-bold ${type === k ? '!bg-neon' : ''} ${k === 'general' ? 'col-span-2' : ''}`}>{k === 'general' ? t.other : t[k]}</button>
          ))}
        </div>
        {type === 'general' && <input value={category} onChange={(e) => setCategory(e.target.value.slice(0, 60))} placeholder={t.other_hint} className={`${field} mt-2`} />}
        {type !== shop.shop_type && <div className="mt-1 text-[12px] text-muted">Changes the tools (e.g. expiry & substitutes for chemists). Your items and books stay as they are.</div>}

        <label className={`${label} mt-4`}>GSTIN</label>
        <input value={gstin} onChange={(e) => setGstin(e.target.value.toUpperCase().replace(/[^0-9A-Z]/g, '').slice(0, 15))}
          placeholder="27ABCDE1234F1Z5" className={`${field} font-mono tracking-wider`} />
        {!gstOk && <div className="mt-1 text-[12px] text-bad">GSTIN has 15 characters</div>}

        <label className={`${label} mt-4`}>Change PIN (optional)</label>
        <div className="grid grid-cols-2 gap-2">
          <input inputMode="numeric" maxLength={4} value={oldPin} onChange={(e) => setOldPin(e.target.value.replace(/\D/g, ''))} placeholder="Current PIN" className={`${field} tnum tracking-[0.3em]`} />
          <input inputMode="numeric" maxLength={4} value={newPin} onChange={(e) => setNewPin(e.target.value.replace(/\D/g, ''))} placeholder="New PIN" className={`${field} tnum tracking-[0.3em]`} />
        </div>

        {msg && <div className="mt-3 text-center text-[13px] font-bold text-bad">{msg}</div>}
        <button disabled={busy || !name.trim() || !gstOk || ((!!oldPin || !!newPin) && (oldPin.length !== 4 || newPin.length !== 4))}
          onClick={save} className="btn-blue mt-5 w-full rounded-full py-4 text-[16px] font-extrabold uppercase tracking-wide">Save</button>
      </div>
    </div>
  )
}
