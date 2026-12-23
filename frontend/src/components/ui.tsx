import React, { createContext, useContext, useState, useCallback, useEffect } from "react";
import { Loader2, CheckCircle2, AlertCircle, X, Inbox } from "lucide-react";

export const Card = ({ title, subtitle, actions, children, className = "" }: any) => (
  <section className={`bg-white rounded-2xl border border-slate-200 shadow-sm fade-in ${className}`}>
    {(title || actions) && (<header className="flex items-start justify-between gap-3 px-5 pt-4 pb-2">
      <div><h3 className="font-semibold text-slate-900">{title}</h3>{subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}</div><div className="flex gap-2">{actions}</div></header>)}
    <div className="p-5 pt-3">{children}</div></section>);

export const Btn = ({ children, onClick, variant = "primary", disabled, icon: Icon, loading, href, title, className = "", type = "button" }: any) => {
  const cls = { primary: "bg-brand-600 text-white hover:bg-brand-500", ghost: "bg-white border border-slate-300 text-slate-700 hover:bg-slate-50", danger: "bg-white border border-red-200 text-red-600 hover:bg-red-50" }[variant as string];
  const inner = (<>{loading ? <Loader2 size={16} className="animate-spin" /> : Icon && <Icon size={16} />}{children}</>);
  const base = `inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition disabled:opacity-50 disabled:cursor-not-allowed ${cls} ${className}`;
  if (href) return <a href={href} title={title} className={base}>{inner}</a>;
  return <button type={type} title={title} onClick={onClick} disabled={disabled || loading} className={base}>{inner}</button>;
};

export const Empty = ({ icon: Icon = Inbox, title, hint, action }: any) => (
  <div className="text-center py-10 text-slate-500"><Icon className="mx-auto mb-3 text-slate-300" size={36} /><p className="font-medium text-slate-700">{title}</p>
    {hint && <p className="text-sm mt-1">{hint}</p>}{action && <div className="mt-4">{action}</div>}</div>);

export const Slider = ({ label, value, min, max, step = 0.01, onChange, hint }: any) => (
  <label className="block" title={hint}><div className="flex justify-between text-xs mb-1"><span className="font-medium text-slate-700">{label}</span>
    <span className="tabular-nums text-brand-600">{Number(value).toFixed(2)}</span></div>
    <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(parseFloat(e.target.value))} /></label>);

export const Progress = ({ done, total }: any) => (<div><div className="h-2 bg-slate-100 rounded-full overflow-hidden"><div className="h-full bg-brand-500 transition-all" style={{ width: `${total ? (100 * done) / total : 0}%` }} /></div>
  <p className="text-xs text-slate-500 mt-1">{done} / {total}</p></div>);

export const Stat = ({ label, value, sub, icon: Icon }: any) => (<div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5 flex items-start gap-4 fade-in">
  <div className="p-2.5 rounded-xl bg-brand-50 text-brand-600"><Icon size={20} /></div><div><p className="text-xs text-slate-500">{label}</p><p className="text-2xl font-semibold text-slate-900">{value}</p>{sub && <p className="text-xs text-slate-400">{sub}</p>}</div></div>);

// ---- toasts ----
const ToastCtx = createContext<(m: string, kind?: "ok" | "err") => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: any) {
  const [t, setT] = useState<any[]>([]);
  const push = useCallback((m: string, kind: "ok" | "err" = "ok") => { const id = Math.random(); setT((x) => [...x, { id, m, kind }]); setTimeout(() => setT((x) => x.filter((y) => y.id !== id)), kind === "err" ? 7000 : 3500); }, []);
  return (<ToastCtx.Provider value={push}>{children}
    <div className="fixed top-4 right-4 z-50 space-y-2 w-80">{t.map((x) => (
      <div key={x.id} className={`fade-in flex gap-2 items-start rounded-xl border px-4 py-3 text-sm shadow-lg bg-white ${x.kind === "err" ? "border-red-200 text-red-700" : "border-emerald-200 text-emerald-700"}`}>
        {x.kind === "err" ? <AlertCircle size={18} /> : <CheckCircle2 size={18} />}<span className="flex-1">{x.m}</span>
        <button onClick={() => setT((y) => y.filter((z) => z.id !== x.id))}><X size={14} /></button></div>))}</div></ToastCtx.Provider>);
}

// ---- shared documents store ----
const DocCtx = createContext<any>({ docs: [], refresh: () => {}, selected: null, select: () => {} });
export const useDocs = () => useContext(DocCtx);
export function DocProvider({ children, loader }: any) {
  const [docs, setDocs] = useState<any[]>([]); const [selected, select] = useState<number | null>(null);
  const refresh = useCallback(async () => { const d = await loader(); setDocs(d); select((s: any) => (s && d.find((x: any) => x.id === s) ? s : d[0]?.id ?? null)); }, []);
  useEffect(() => { refresh().catch(() => {}); }, []);
  return <DocCtx.Provider value={{ docs, refresh, selected, select }}>{children}</DocCtx.Provider>;
}

export const DocSelect = ({ label = "Document" }: any) => {
  const { docs, selected, select } = useDocs();
  return (<label className="block text-xs font-medium text-slate-600">{label}
    <select value={selected ?? ""} onChange={(e) => select(Number(e.target.value))} className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800">
      {docs.length === 0 && <option value="">No documents uploaded</option>}
      {docs.map((d: any) => <option key={d.id} value={d.id}>#{d.id} · {d.filename} · p{d.page}{d.ground_truth ? " · has ground truth" : ""}</option>)}</select></label>);
};

export const Select = ({ label, value, onChange, options }: any) => (<label className="block text-xs font-medium text-slate-600">{label}
  <select value={value} onChange={(e) => onChange(e.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800">
    {options.map((o: any) => <option key={o.value} value={o.value} disabled={o.disabled}>{o.label}</option>)}</select></label>);

export const Tabs = ({ tabs, value, onChange }: any) => (<div className="inline-flex rounded-lg bg-slate-100 p-1 text-sm flex-wrap">{tabs.map((t: any) => (
  <button key={t.value} onClick={() => onChange(t.value)} className={`px-3 py-1.5 rounded-md transition ${value === t.value ? "bg-white shadow text-navy-900 font-medium" : "text-slate-600 hover:text-slate-900"}`}>{t.label}</button>))}</div>);

export const Page = ({ title, subtitle, children, right }: any) => (<div className="max-w-7xl mx-auto p-4 md:p-8 space-y-6">
  <div className="flex flex-wrap items-end justify-between gap-3"><div><h1 className="text-2xl font-semibold text-navy-900">{title}</h1>{subtitle && <p className="text-sm text-slate-500 mt-1 max-w-3xl">{subtitle}</p>}</div>{right}</div>{children}</div>);

export const Badge = ({ children, tone = "blue" }: any) => (<span className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${tone === "amber" ? "bg-amber-50 text-amber-700" : tone === "green" ? "bg-emerald-50 text-emerald-700" : "bg-brand-50 text-brand-600"}`}>{children}</span>);
