import { Gift, ShieldCheck, Share2, Trophy, Users, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "@/shared/ui";

function Tile({ icon: Icon, title, children, className }: { icon: LucideIcon; title: string; children: ReactNode; className: string }) {
  return (
    <div className={cx("absolute w-56 rounded-2xl border border-border bg-bg p-4 shadow-[0_18px_40px_-18px_rgb(118_83_252/35%)]", className)}>
      <div className="mb-3 flex items-center gap-3">
        <span className="flex size-10 items-center justify-center rounded-xl bg-primary-soft text-primary">
          <Icon size={20} strokeWidth={1.75} />
        </span>
        <b className="leading-tight text-heading">{title}</b>
      </div>
      {children}
    </div>
  );
}

/** Form on the shell background, a rounded cover card next to it on wide screens. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="app-height box-border flex gap-2 overflow-auto p-2">
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-1 items-center justify-center px-4 py-8">
          <div className="w-full max-w-[380px]">
            <div className="mb-8 flex flex-col items-center text-center">
              <span className="mb-4 flex size-14 items-center justify-center rounded-2xl bg-[#7653fc] text-white">
                <Gift size={28} strokeWidth={1.75} />
              </span>
              <h1 className="m-0 text-[26px] leading-8 font-bold text-heading">Konkurs boshqaruvi</h1>
            </div>
            {children}
          </div>
        </div>
        <p className="m-0 flex items-center gap-2 border-t border-border px-2 py-3 text-xs text-muted">
          <ShieldCheck size={14} /> Himoyalangan ulanish · versiya {__APP_VERSION__}
        </p>
      </div>
      <div className="relative hidden w-[58%] shrink-0 overflow-hidden rounded-[22px] bg-bg p-14 lg:block">
        <p className="m-0 text-[13px] font-bold tracking-wide text-primary">Giveaway · admin panel</p>
        <h2 className="m-0 mt-3 max-w-xl text-[34px] leading-tight font-bold tracking-tight text-heading">Konkurs va referallarni bir joyda boshqaring</h2>
        <p className="m-0 mt-3 max-w-lg text-base text-muted">Ishtirokchilar, majburiy kanallar, takliflar va shaffof g'olib aniqlash.</p>
        <div className="relative mx-auto mt-12 h-[330px] max-w-[620px]">
          <Tile icon={Users} title="Ishtirokchilar" className="top-0 left-0">
            <svg viewBox="0 0 200 44" className="w-full" aria-hidden>
              <path d="M0 38C30 34 40 26 70 28S120 12 150 14s30-8 50-10" fill="none" stroke="#2fae60" strokeWidth="2.5" />
            </svg>
          </Tile>
          <Tile icon={Share2} title="Referallar" className="top-10 right-0">
            <div className="flex h-11 items-end gap-2">
              {[30, 45, 40, 60, 72, 88, 100].map((h) => (
                <span key={h} className="flex-1 rounded-t bg-primary" style={{ height: `${h}%`, opacity: 0.35 + h / 160 }} />
              ))}
            </div>
          </Tile>
          <Tile icon={Trophy} title="Adolatli tanlov" className="bottom-0 left-[28%]">
            <p className="m-0 rounded-lg bg-subtle px-2.5 py-1.5 font-mono text-[11px] text-muted">HMAC-SHA256 · tekshiriladi</p>
          </Tile>
        </div>
        <svg viewBox="0 0 800 200" preserveAspectRatio="none" className="pointer-events-none absolute inset-x-0 bottom-0 h-40 w-full" aria-hidden>
          <path d="M0 120C150 40 260 160 420 130S660 20 800 70v130H0Z" fill="#7653fc" opacity=".08" />
          <path d="M0 160c140-30 280 30 420 0s250-50 380 0v40H0Z" fill="#7653fc" opacity=".08" />
        </svg>
      </div>
    </div>
  );
}
