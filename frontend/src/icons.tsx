// Minimal 1.75px line icons (24px grid).
type P = { className?: string }
const S = ({ children, className = 'h-5 w-5' }: P & { children: React.ReactNode }) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden>{children}</svg>
)

export const Mic = (p: P) => <S {...p}><rect x="9" y="3" width="6" height="12" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></S>
export const Keyboard = (p: P) => <S {...p}><rect x="3" y="6" width="18" height="12" rx="3" /><path d="M7 10h.01M11 10h.01M15 10h.01M7 14h10" /></S>
export const Camera = (p: P) => <S {...p}><path d="M4 8h3l1.5-2h7L17 8h3v11H4z" /><circle cx="12" cy="13" r="3.5" /></S>
export const Check = (p: P) => <S {...p}><path d="m5 12.5 4.5 4.5L19 7.5" /></S>
export const Pencil = (p: P) => <S {...p}><path d="M4 20h4L19 9l-4-4L4 16z" /></S>
export const X = (p: P) => <S {...p}><path d="M6 6l12 12M18 6 6 18" /></S>
export const Chevron = (p: P) => <S {...p}><path d="m9 6 6 6-6 6" /></S>
export const TrendDown = (p: P) => <S {...p}><path d="m3 7 6 6 4-4 8 8M21 11v6h-6" /></S>
export const Clock = (p: P) => <S {...p}><circle cx="12" cy="12" r="8.5" /><path d="M12 7.5V12l3 2" /></S>
export const Book = (p: P) => <S {...p}><path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z" /><path d="M5 17a3 3 0 0 1 3-3h11" /></S>
export const Receipt = (p: P) => <S {...p}><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z" /><path d="M9 8h6M9 12h6" /></S>
export const Box = (p: P) => <S {...p}><path d="m3 7.5 9-4.5 9 4.5v9L12 21l-9-4.5z" /><path d="m3 7.5 9 4.5 9-4.5M12 12v9" /></S>
export const Wallet = (p: P) => <S {...p}><rect x="3" y="6" width="18" height="13" rx="3" /><path d="M16 12.5h.01M3 9h18" /></S>
export const Undo = (p: P) => <S {...p}><path d="M9 14 4 9l5-5" /><path d="M4 9h10a6 6 0 0 1 0 12h-3" /></S>
export const Chart = (p: P) => <S {...p}><path d="M4 20V10M10 20V4M16 20v-7M22 20H2" /></S>
export const Spark = (p: P) => <S {...p}><path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M18 6l-2.5 2.5M8.5 15.5 6 18" /></S>
export const Pill = (p: P) => <S {...p}><rect x="3" y="8.5" width="18" height="7" rx="3.5" transform="rotate(-45 12 12)" /><path d="m9.5 9.5 5 5" /></S>
export const User = (p: P) => <S {...p}><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></S>
export const Help = (p: P) => <S {...p}><circle cx="12" cy="12" r="9" /><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01" /></S>
export const Megaphone = (p: P) => <S {...p}><path d="M4 10v4h3l7 4V6L7 10z" /><path d="M18 9a4 4 0 0 1 0 6" /></S>
export const Shield = (p: P) => <S {...p}><path d="M12 3 5 6v6c0 4.5 3 7.5 7 9 4-1.5 7-4.5 7-9V6z" /></S>
export const Send = (p: P) => <S {...p}><path d="M5 12h14M13 6l6 6-6 6" /></S>
export const Upload = (p: P) => <S {...p}><path d="M12 16V4M7 9l5-5 5 5M4 20h16" /></S>
export const Back = (p: P) => <S {...p}><path d="m15 6-6 6 6 6" /></S>
export const Store = (p: P) => <S {...p}><path d="M4 9 5.5 4h13L20 9M4 9h16v11H4zM4 9a2.7 2.7 0 0 0 5.3 0 2.7 2.7 0 0 0 5.4 0A2.7 2.7 0 0 0 20 9M10 20v-5h4v5" /></S>
export const Bowl = (p: P) => <S {...p}><path d="M3 11h18a9 9 0 0 1-18 0zM8 20h8M9 7c0-1.5 1-2 1-3.5M14 7c0-1.5 1-2 1-3.5" /></S>
export const Truck = (p: P) => <S {...p}><path d="M3 6h11v10H3zM14 10h4l3 3v3h-7" /><circle cx="7" cy="18" r="1.8" /><circle cx="17" cy="18" r="1.8" /></S>
