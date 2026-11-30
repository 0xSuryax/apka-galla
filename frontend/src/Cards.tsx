import { useState } from 'react'
import type { Card } from './api'
import { rs } from './api'
import * as I from './icons'

export type CardActions = {
  t: Record<string, string>
  pendingDraftId: string | null
  onConfirm: (draftId: string, pin?: string) => void
  onChange: (draftId: string) => void
  onCancel: (draftId: string) => void
  onChoose: (clarifyId: string, id: number) => void
  draftStatus: Record<string, 'pending' | 'committed' | 'cancelled' | 'editing'>
}

const qty = (q: number) => (Number.isInteger(q) ? String(q) : q.toFixed(2).replace(/0+$/, ''))

function Shell({ children, icon, title, badge }: { children: React.ReactNode; icon?: React.ReactNode; title?: React.ReactNode; badge?: React.ReactNode }) {
  return (
    <div className="glass rise rounded-3xl p-4">
      {(title || badge) && (
        <div className="mb-3 flex items-center gap-2.5">
          {icon && <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl border-2 border-ink bg-neon text-ink">{icon}</span>}
          <div className="min-w-0 flex-1 truncate text-[17px] font-extrabold tracking-tight">{title}</div>
          {badge}
        </div>
      )}
      {children}
    </div>
  )
}

function Status({ s }: { s?: string }) {
  const map: Record<string, [string, string]> = {
    committed: ['Saved', 'bg-good text-white'],
    cancelled: ['Cancelled', 'bg-paper text-muted'],
    editing: ['Editing', 'bg-lilac text-ink'],
    pending: ['Draft', 'bg-neon text-ink'],
  }
  const [label, cls] = map[s ?? 'pending']
  return <span className={`chip px-2.5 py-0.5 text-[11px] font-extrabold uppercase tracking-wider ${cls}`}>{label}</span>
}

function ConfirmBar({ card, a, needsPin }: { card: Card; a: CardActions; needsPin?: boolean }) {
  const [pin, setPin] = useState('')
  const st = a.draftStatus[card.draft_id] ?? 'pending'
  if (st !== 'pending' && st !== 'editing') return null
  const isBill = card.type === 'bill'
  return (
    <div className="mt-4 space-y-2.5">
      {needsPin && (
        <div className="flex items-center gap-2 rounded-2xl border-2 border-ink bg-paper px-3">
          <I.Shield className="h-4 w-4 text-muted" />
          <input inputMode="numeric" pattern="\d*" maxLength={4} value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))}
            placeholder={`${a.t.pin}`} aria-label="Owner PIN"
            className="tnum w-full bg-transparent py-3 text-lg font-semibold tracking-[0.5em] outline-none placeholder:tracking-normal placeholder:font-normal placeholder:text-faint" />
        </div>
      )}
      <div className="flex gap-2">
        <button onClick={() => a.onConfirm(card.draft_id, needsPin ? pin : undefined)} disabled={needsPin && pin.length !== 4}
          className="btn-blue flex flex-[2] items-center justify-center gap-2 rounded-full py-3.5 text-[17px] font-extrabold uppercase tracking-wide">
          <I.Check className="h-5 w-5" /> {a.t.ok}
        </button>
        <button onClick={() => (isBill ? a.onChange(card.draft_id) : a.onCancel(card.draft_id))}
          className="btn-neon flex flex-1 items-center justify-center gap-1.5 rounded-full py-3.5 text-[15px] font-extrabold">
          {isBill ? <><I.Pencil className="h-4 w-4" />{a.t.change}</> : <><I.X className="h-4 w-4" />{a.t.cancel}</>}
        </button>
      </div>
      {isBill && <button onClick={() => a.onCancel(card.draft_id)} className="w-full py-1 text-[13px] font-bold text-muted underline">{a.t.cancel}</button>}
    </div>
  )
}

const Row = ({ l, r, strong }: { l: React.ReactNode; r: React.ReactNode; strong?: boolean }) => (
  <div className={`flex items-baseline justify-between gap-3 ${strong ? 'text-[17px] font-semibold' : 'text-[14px]'}`}>
    <span className="min-w-0">{l}</span><span className="tnum shrink-0">{r}</span>
  </div>
)

const Divider = () => <div className="my-3 border-t-2 border-dashed border-ink/70" />

function Lines({ lines, purchase }: { lines: any[]; purchase?: boolean }) {
  return (
    <div className="space-y-2.5">
      {lines.map((l: any, i: number) => (
        <div key={i}>
          <div className="flex items-baseline justify-between gap-3">
            <div className="min-w-0 text-[15px]"><span className="display tnum mr-1.5 text-[24px] leading-none text-blue">{qty(l.qty)}</span><span className="text-muted">×</span> {l.name}
              {l.new_item && <span className="chip ml-1.5 bg-neon px-1.5 py-0 text-[10px] font-extrabold uppercase">New</span>}</div>
            <div className="tnum text-[15px] font-semibold">{rs(l.amount_paise)}</div>
          </div>
          <div className="mt-0.5 flex justify-between gap-2 text-[12px] text-faint">
            {purchase ? (
              <><span>{[l.batch_no && `Batch ${l.batch_no}`, l.expiry && `exp ${l.expiry.slice(0, 7)}`,
                l.new_item && `sell ${rs(l.new_item.mrp_paise)}${l.new_item.price_from_invoice ? ' (MRP on invoice)' : ' (= cost, set price later)'}`].filter(Boolean).join(' · ')}</span>
                <span className="tnum">stock {qty(l.stock_before)} → <span className="font-semibold text-ink">{qty(l.stock_after)}</span></span></>
            ) : (
              <><span>{l.batches.filter((b: any) => b.batch_no).map((b: any) => `${b.batch_no}${b.expiry ? ' · ' + b.expiry.slice(0, 7) : ''}`).join(', ')}</span>
                <span className="tnum">{rs(l.rate_paise)} · {l.gst_rate}%</span></>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}

function Khata({ before, after }: { before: number; after: number }) {
  return (
    <div className="mt-3 flex items-center justify-between rounded-2xl border-2 border-ink bg-lilac px-3.5 py-2.5">
      <span className="text-[12px] font-extrabold uppercase tracking-wider">Khata</span>
      <span className="tnum flex items-baseline text-[15px]"><span className="font-semibold text-muted line-through decoration-2">{rs(before)}</span><span className="mx-2 font-extrabold text-blue">→</span><span className="display text-[26px] leading-none">{rs(after)}</span></span>
    </div>
  )
}

function BillCard({ c, a }: { c: Card; a: CardActions }) {
  const mode: Record<string, string> = { udhaar: 'Udhaar', cash: 'Cash', upi: 'UPI' }
  return (
    <Shell icon={<I.Receipt className="h-4 w-4" />} title={c.party_name ?? 'Cash bill'} badge={<Status s={a.draftStatus[c.draft_id]} />}>
      <Lines lines={c.lines} />
      <Divider />
      <div className="space-y-1 text-muted"><Row l="Taxable" r={rs(c.taxable_paise)} /><Row l="GST" r={rs(c.gst_paise)} /></div>
      <div className="mt-2 flex items-baseline justify-between">
        <span className="text-[13px] font-extrabold uppercase tracking-wider">Total <span className="chip ml-1 bg-neon px-2 py-0.5 text-[11px] font-extrabold uppercase tracking-wider text-ink">{mode[c.payment_mode]}</span></span>
        <span className="display tnum text-[44px] leading-none">{rs(c.total_paise)}</span>
      </div>
      {c.party_name && <Khata before={c.khata_before_paise} after={c.khata_after_paise} />}
      {c.warnings?.length > 0 && <div className="mt-2 text-[13px] text-bad">{c.warnings.map((w: any) => `${w.item}: short by ${qty(w.short_by)}`).join('; ')}</div>}
      <ConfirmBar card={c} a={a} />
    </Shell>
  )
}

function PaymentCard({ c, a }: { c: Card; a: CardActions }) {
  return (
    <Shell icon={<I.Wallet className="h-4 w-4" />} title={c.party_name} badge={<Status s={a.draftStatus[c.draft_id]} />}>
      <div className="flex items-baseline justify-between"><span className="text-[15px] text-muted">{c.party_kind === 'customer' ? 'Received' : 'Paid'}</span><span className="display tnum text-[44px] leading-none">{rs(c.amount_paise)}</span></div>
      <Khata before={c.khata_before_paise} after={c.khata_after_paise} />
      <ConfirmBar card={c} a={a} />
    </Shell>
  )
}

function PurchaseCard({ c, a }: { c: Card; a: CardActions }) {
  return (
    <Shell icon={<I.Box className="h-4 w-4" />} title={c.party_name ?? 'Purchase'} badge={<Status s={a.draftStatus[c.draft_id]} />}>
      <Lines lines={c.lines} purchase />
      <Divider />
      <div className="space-y-1 text-muted"><Row l="Taxable" r={rs(c.taxable_paise)} /><Row l="GST" r={rs(c.gst_paise)} /></div>
      <div className="mt-2 flex items-baseline justify-between"><span className="text-[13px] font-extrabold uppercase tracking-wider">Total · {c.payment_mode === 'udhaar' ? 'Udhaar' : 'Cash'}</span><span className="display tnum text-[44px] leading-none">{rs(c.total_paise)}</span></div>
      {c.lines.some((l: any) => l.new_item) && <div className="mt-2 text-[12px] font-bold">New items are added to your catalogue when you confirm.</div>}
      {c.unknown_items?.length > 0 && <div className="mt-2 text-[13px] text-bad">Skipped (no rate on invoice): {c.unknown_items.join(', ')}</div>}
      <ConfirmBar card={c} a={a} />
    </Shell>
  )
}

function UndoCard({ c, a }: { c: Card; a: CardActions }) {
  return (
    <Shell icon={<I.Undo className="h-4 w-4" />} title="Undo last entry" badge={<Status s={a.draftStatus[c.draft_id]} />}>
      <div className="flex items-baseline justify-between">
        <span className="text-[14px] text-muted">{c.kind === 'payment' ? 'Payment' : c.kind === 'purchase' ? 'Purchase' : c.kind === 'waiver' ? 'Udhaar maafi' : c.kind === 'plan' ? 'Changes' : 'Bill'} {c.number ?? ''}{c.party_name ? ` · ${c.party_name}` : ''}</span>
        <span className="display tnum text-[34px] leading-none">{rs(c.amount_paise)}</span>
      </div>
      <div className="mt-1 text-[12px] text-faint">Posts reversing entries. Nothing is deleted.</div>
      <ConfirmBar card={c} a={a} needsPin />
    </Shell>
  )
}

function RemindersCard({ c, a }: { c: Card; a: CardActions }) {
  return (
    <Shell icon={<I.Megaphone className="h-4 w-4" />} title="Udhaar reminders" badge={<Status s={a.draftStatus[c.draft_id]} />}>
      <div className="space-y-1.5">{c.parties.map((p: any) => <Row key={p.party_id} l={p.name} r={rs(p.balance_paise)} />)}</div>
      <ConfirmBar card={c} a={a} needsPin />
    </Shell>
  )
}

function WaiverCard({ c, a }: { c: Card; a: CardActions }) {
  return (
    <Shell icon={<I.Book className="h-4 w-4" />} title={c.parties.length > 1 ? `Udhaar maafi · ${c.parties.length} customers` : `Udhaar maafi · ${c.parties[0]?.name}`} badge={<Status s={a.draftStatus[c.draft_id]} />}>
      <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">{c.parties.map((p: any) => <Row key={p.party_id} l={p.name} r={<span className="font-semibold">{rs(p.balance_paise)}</span>} />)}</div>
      <Divider />
      <div className="flex items-baseline justify-between">
        <span className="text-[13px] font-extrabold uppercase tracking-wider">Write off</span>
        <span className="display tnum text-[40px] leading-none text-bad">{rs(c.total_paise)}</span>
      </div>
      <div className="mt-1 text-[12px] text-faint">Khata goes to ₹0 for these customers; booked as "udhaar waived" expense. Undo can reverse it.</div>
      <ConfirmBar card={c} a={a} needsPin />
    </Shell>
  )
}

function NewItemCard({ c, a }: { c: Card; a: CardActions }) {
  return (
    <Shell icon={<I.Box className="h-4 w-4" />} title={`New item · ${c.name}`} badge={<Status s={a.draftStatus[c.draft_id]} />}>
      <div className="flex items-baseline justify-between">
        <span className="text-[14px] text-muted">Selling price (MRP) / {c.unit}</span>
        <span className="display tnum text-[40px] leading-none">{rs(c.mrp_paise)}</span>
      </div>
      <div className="mt-1 space-y-0.5 text-muted"><Row l={`GST ${c.gst_rate}% (incl.)`} r={rs(c.gst_paise)} />{c.qty > 0 && <Row l="Opening stock" r={`${qty(c.qty)} ${c.unit}`} />}</div>
      {c.similar?.length > 0 && (
        <div className="mt-3 rounded-2xl border-2 border-ink bg-lilac px-3 py-2 text-[13px]">
          <div className="font-extrabold">Already in catalogue:</div>
          {c.similar.map((x: any) => <div key={x.id} className="flex justify-between"><span>{x.name}</span><span className="tnum">{rs(x.mrp_paise)}</span></div>)}
          <div className="mt-0.5 text-[12px] text-muted">Confirm only if this is a different product.</div>
        </div>
      )}
      <ConfirmBar card={c} a={a} />
    </Shell>
  )
}

const human = (c: string) => c.replace(/_paise$/, '').replace(/_/g, ' ')
const cell = (col: string, v: any) => v == null ? '—' : col.endsWith('_paise') && typeof v === 'number' ? rs(v) : typeof v === 'number' ? (Number.isInteger(v) ? String(v) : v.toFixed(2)) : String(v)

function TableCard({ c }: { c: Card }) {
  const [sql, setSql] = useState(false)
  return (
    <Shell icon={<I.Chart className="h-4 w-4" />} title={c.question}>
      {c.rows.length === 0 ? <div className="text-[14px] text-muted">No rows.</div> : (
        <div className="-mx-1 max-h-72 overflow-auto">
          <table className="w-full text-[13.5px]">
            <thead><tr>{c.columns.map((h: string) => <th key={h} className="border-b-2 border-ink px-1 py-1 text-left text-[11px] font-extrabold uppercase tracking-wider">{human(h)}</th>)}</tr></thead>
            <tbody>{c.rows.map((r: any[], i: number) => (
              <tr key={i} className="border-b border-ink/10">{r.map((v, j) => <td key={j} className={`px-1 py-1.5 ${typeof v === 'number' ? 'tnum text-right font-semibold' : ''}`}>{cell(c.columns[j], v)}</td>)}</tr>
            ))}</tbody>
          </table>
        </div>
      )}
      {c.truncated && <div className="mt-1 text-[12px] text-faint">Showing first 50 rows.</div>}
      <button onClick={() => setSql((v) => !v)} className="mt-2 text-[11px] font-bold uppercase tracking-wider text-muted underline">{sql ? 'hide query' : 'how was this computed?'}</button>
      {sql && <pre className="mt-1 whitespace-pre-wrap break-all rounded-xl border-2 border-ink bg-paper p-2 font-mono text-[11px] leading-snug">{c.sql}</pre>}
    </Shell>
  )
}

function PlanCard({ c, a }: { c: Card; a: CardActions }) {
  return (
    <Shell icon={<I.Pencil className="h-4 w-4" />} title={c.summary} badge={<Status s={a.draftStatus[c.draft_id]} />}>
      <ol className="space-y-2">
        {c.steps.map((st: any) => (
          <li key={st.n} className="flex gap-2.5 text-[14.5px] leading-snug">
            <span className="grid h-6 w-6 shrink-0 place-items-center rounded-md border-2 border-ink bg-neon text-[12px] font-extrabold">{st.n}</span>
            <span>{st.label}</span>
          </li>
        ))}
      </ol>
      <div className="mt-2 text-[12px] text-faint">All steps happen together in one transaction; undo reverses all of them.</div>
      <ConfirmBar card={c} a={a} needsPin={c.requires_pin} />
    </Shell>
  )
}

function SkillCard({ c }: { c: Card }) {
  return (
    <Shell icon={<I.Spark className="h-4 w-4" />} title={`Command saved · “${c.name}”`}>
      <div className="text-[13px] text-muted">Say “{c.name}” any time. It runs:</div>
      <ol className="mt-1.5 list-inside list-decimal text-[14px]">{c.calls.map((x: any, i: number) => <li key={i}><b>{x.name.replace(/_/g, ' ')}</b>{x.args?.summary ? ` · ${x.args.summary}` : x.args?.question ? ` · ${x.args.question}` : ''}</li>)}</ol>
      <div className="mt-1.5 text-[12px] text-faint">Re-checked every time; changes still need your confirmation.</div>
    </Shell>
  )
}

function NewPartyCard({ c, a }: { c: Card; a: CardActions }) {
  return (
    <Shell icon={<I.User className="h-4 w-4" />} title={`New khata · ${c.name}`} badge={<Status s={a.draftStatus[c.draft_id]} />}>
      <div className="flex items-baseline justify-between">
        <span className="text-[14px] text-muted">{c.kind === 'supplier' ? 'Supplier' : 'Customer'}{c.phone ? ` · ${c.phone}` : ''}</span>
        <span className="display tnum text-[34px] leading-none">{rs(0)}</span>
      </div>
      {c.similar?.length > 0 && (
        <div className="mt-3 rounded-2xl border-2 border-ink bg-lilac px-3 py-2 text-[13px]">
          <div className="font-extrabold">Similar names already have a khata:</div>
          {c.similar.map((x: any) => <div key={x.id}>{x.name}</div>)}
          <div className="mt-0.5 text-[12px] text-muted">Confirm only if this is a different person.</div>
        </div>
      )}
      <ConfirmBar card={c} a={a} />
    </Shell>
  )
}

function ListCard({ icon, title, rows, empty }: { icon: React.ReactNode; title: string; rows: [React.ReactNode, React.ReactNode][]; empty?: string }) {
  return (
    <Shell icon={icon} title={title}>
      {rows.length === 0 ? <div className="text-[14px] text-muted">{empty ?? '—'}</div> :
        <div className="divide-y divide-ink/15">{rows.map(([l, r], i) => <div key={i} className="py-2"><Row l={l} r={r} /></div>)}</div>}
    </Shell>
  )
}

function Stat({ label, value, tone = '' }: { label: string; value: string; tone?: string }) {
  return <div className="rounded-2xl border-2 border-ink bg-paper p-3"><div className="text-[11px] font-medium uppercase tracking-wide text-faint">{label}</div><div className={`display tnum mt-1 text-[28px] leading-none ${tone}`}>{value}</div></div>
}

export function CardView({ c, a }: { c: Card; a: CardActions }) {
  switch (c.type) {
    case 'bill': return <BillCard c={c} a={a} />
    case 'payment': return <PaymentCard c={c} a={a} />
    case 'purchase': return <PurchaseCard c={c} a={a} />
    case 'undo': return <UndoCard c={c} a={a} />
    case 'reminders': return <RemindersCard c={c} a={a} />
    case 'waiver': return <WaiverCard c={c} a={a} />
    case 'table': return <TableCard c={c} />
    case 'plan': return <PlanCard c={c} a={a} />
    case 'skill': return <SkillCard c={c} />
    case 'new_item': return <NewItemCard c={c} a={a} />
    case 'new_party': return <NewPartyCard c={c} a={a} />
    case 'day_summary':
      return (
        <Shell icon={<I.Chart className="h-4 w-4" />} title={c.date}>
          <div className="grid grid-cols-2 gap-2">
            <Stat label="Sales" value={rs(c.sales_paise)} tone="text-good" />
            <Stat label="Bills" value={String(c.bills)} />
            <Stat label="Cash in" value={rs(c.cash_net_paise)} />
            <Stat label="Udhaar given" value={rs(c.udhaar_given_paise)} tone="text-accent" />
            <Stat label="Received" value={rs(c.payments_received_paise)} />
            <Stat label="GST" value={rs(c.gst_paise)} />
          </div>
          <div className="mt-3 text-muted"><Row l="Total udhaar receivable" r={<span className="font-semibold text-ink">{rs(c.receivable_paise)}</span>} /></div>
        </Shell>
      )
    case 'insights':
      return <ListCard icon={<I.Spark className="h-4 w-4" />} title={`Top sellers · ${c.days} days`} rows={c.top.map((t: any, i: number) => [<span key="l"><span className="tnum mr-2 text-faint">{i + 1}</span>{t.name}</span>, <span key="r"><span className="font-semibold">{qty(t.qty)}</span> <span className="text-faint">· {rs(t.amount_paise)}</span></span>])} />
    case 'low_stock':
      return <ListCard icon={<I.TrendDown className="h-4 w-4" />} title="Running low" empty="All stocked" rows={c.items.map((t: any) => [t.name, <span key="r" className={`font-semibold ${t.qty <= 0 ? 'text-bad' : 'text-accent'}`}>{qty(t.qty)} <span className="font-normal text-faint">/ {qty(t.reorder_level)} {t.unit}</span></span>])} />
    case 'near_expiry':
      return <ListCard icon={<I.Clock className="h-4 w-4" />} title={`Expiring in ${c.days} days`} empty="Nothing expiring" rows={c.items.map((t: any) => [<span key="l">{t.name} <span className="text-[12px] text-faint">{t.batch_no}</span></span>, <span key="r"><span className="font-semibold text-bad">{t.expiry}</span> <span className="text-faint">· {qty(t.qty)}</span></span>])} />
    case 'substitutes':
      return <ListCard icon={<I.Pill className="h-4 w-4" />} title={`${c.item}${c.salt ? ' · ' + c.salt : ''}`} empty="No substitute in stock" rows={c.items.map((t: any) => [t.name, <span key="r">{rs(t.mrp_paise)} <span className="text-faint">· {qty(t.qty)} {t.unit}</span></span>])} />
    case 'stock':
      return <ListCard icon={<I.Box className="h-4 w-4" />} title="Stock" rows={c.items.flatMap((t: any) => [[<span key="l" className="font-semibold">{t.name}</span>, <span key="r" className={`font-semibold ${t.qty <= t.reorder_level ? 'text-bad' : ''}`}>{qty(t.qty)} {t.unit}</span>], ...t.batches.map((b: any) => [<span key="bl" className="pl-3 text-[13px] text-faint">{b.batch_no} · exp {b.expiry}</span>, <span key="br" className="text-[13px] text-muted">{qty(b.qty)}</span>])])} />
    case 'party':
      return (
        <Shell icon={<I.User className="h-4 w-4" />} title={c.name}>
          <div className="flex items-baseline justify-between"><span className="text-[14px] text-muted">{c.kind === 'customer' ? 'Udhaar baaki' : 'Payable'}</span><span className="display tnum text-[38px] leading-none">{rs(Math.abs(c.balance_paise))}</span></div>
          {c.phone && <a className="mt-1 inline-block text-[13px] font-medium text-accent" href={`tel:${c.phone}`}>{c.phone}</a>}
          {c.recent?.length > 0 && <><Divider /><div className="space-y-1 text-muted">{c.recent.map((r: any) => <Row key={r.number} l={`${r.number} · ${r.created_at.slice(0, 10)}`} r={`${rs(r.total_paise)} · ${r.payment_mode}`} />)}</div></>}
        </Shell>
      )
    case 'choose':
      return (
        <Shell icon={<I.Help className="h-4 w-4" />} title={c.query}>
          <div className="grid gap-2">
            {c.options.map((o: any) => (
              <button key={o.id} onClick={() => a.onChoose(c.clarify_id, o.id)}
                className="btn-paper flex items-center justify-between rounded-2xl px-4 py-3.5 text-left">
                <span><span className="block text-[17px] font-extrabold">{o.name}</span>{o.detail && <span className="tnum block text-[13px] text-muted">{o.detail}</span>}</span>
                <I.Chevron className="h-5 w-5" />
              </button>
            ))}
          </div>
        </Shell>
      )
    case 'error':
      return <div className="rise rounded-2xl border-2 border-ink bg-bad px-4 py-3 text-[14px] font-bold text-white shadow-[3px_3px_0_#111]">{c.code === 'not_found' ? `“${c.text}” not found` : c.code}</div>
    default:
      return null
  }
}
