import { useState } from 'react'
// Shown when SARVAM_API_KEY is missing: the app still works fully locally.
export function KeyNotSet({ className = '' }: { className?: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div className={`rounded-2xl border-2 border-ink bg-neon px-3 py-2 text-ink shadow-[3px_3px_0_#111] ${className}`}>
      <button onClick={() => setOpen((v) => !v)} className="flex w-full items-center justify-between text-left">
        <span className="text-[13px] font-extrabold">Key not set · running in local mode</span>
        <span className="text-[11px] font-bold underline">{open ? 'hide' : 'what works?'}</span>
      </button>
      {open && (
        <div className="mt-1.5 space-y-0.5 text-[12px] font-medium leading-snug">
          <div>✓ Typed billing, khata, stock, day summary, undo: local rule-based parser + ledger</div>
          <div>✓ Voice via the browser's speech recognition (Chrome)</div>
          <div>✓ “sample” invoice: purchase flow from sample OCR text</div>
          <div>✗ Sarvam speech, Live full-duplex mode, photo OCR, Gemma 4</div>
          <div className="pt-1 font-bold">To enable: copy .env.example to .env, set SARVAM_API_KEY, run docker compose up again.</div>
        </div>
      )}
    </div>
  )
}
