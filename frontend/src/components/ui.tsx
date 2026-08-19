import { ReactNode } from "react";

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-xl border border-slate-800 bg-slate-900/50 p-5 ${className}`}>
      {children}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    PASS: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
    SUCCESS: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
    WARNING: "bg-amber-500/15 text-amber-400 border-amber-500/30",
    FAIL: "bg-red-500/15 text-red-400 border-red-500/30",
    FAILED: "bg-red-500/15 text-red-400 border-red-500/30",
    REPAIRED: "bg-blue-500/15 text-blue-400 border-blue-500/30",
    RUNNING: "bg-blue-500/15 text-blue-400 border-blue-500/30",
    PENDING: "bg-slate-500/15 text-slate-400 border-slate-500/30",
    SKIPPED: "bg-slate-500/15 text-slate-500 border-slate-500/30",
  };
  const style = styles[status] || styles.PENDING;
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${style}`}>
      {status}
    </span>
  );
}

export function LoadingSpinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 text-slate-400">
      <div className="h-4 w-4 animate-spin rounded-full border-2 border-slate-600 border-t-brand-400" />
      {label && <span className="text-sm">{label}</span>}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
      {message}
    </div>
  );
}

export function PageHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="mb-6">
      <h2 className="text-2xl font-semibold text-white">{title}</h2>
      {subtitle && <p className="mt-1 text-sm text-slate-400">{subtitle}</p>}
    </div>
  );
}
