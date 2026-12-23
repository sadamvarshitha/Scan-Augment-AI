import React, { useEffect, useRef, useState } from "react";
import { Download, Maximize2, ZoomIn, ZoomOut, Trash2, X, Images } from "lucide-react";
import { api, pct } from "../api"; import { Page, Card, Btn, Empty, Tabs, useToast, useDocs, Badge } from "../components/ui";

export default function Gallery({ go }: any) {
  const { docs } = useDocs(); const toast = useToast();
  const [items, setItems] = useState<any[]>([]); const [filter, setFilter] = useState<number | 0>(0); const [sel, setSel] = useState<any>(null);
  const [view, setView] = useState("side"); const [zoom, setZoom] = useState(1); const [split, setSplit] = useState(50); const box = useRef<HTMLDivElement>(null);
  const load = () => api.generated(filter || undefined).then((r) => { setItems(r); setSel((s: any) => r.find((x: any) => x.id === s?.id) || r[0] || null); }).catch((e) => toast(e.message, "err"));
  useEffect(() => { load(); }, [filter]);
  const remove = async () => { if (!sel || !confirm("Delete this generated image?")) return; await api.delGen(sel.id); toast("Deleted"); load(); };
  const full = () => box.current?.requestFullscreen?.();
  const src = sel && { o: api.docImg(sel.document_id, 1600), a: api.genImg(sel.id, 1600) };
  return (
    <Page title="Generated Images" subtitle="Compare original and augmented pages, inspect parameters, download results." right={
      <select value={filter} onChange={(e) => setFilter(+e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"><option value={0}>All documents</option>{docs.map((d: any) => <option key={d.id} value={d.id}>#{d.id} {d.filename} p{d.page}</option>)}</select>}>
      {items.length === 0 ? <Card><Empty icon={Images} title="No generated images yet" hint="Use the Augmentation Studio or AI Image Generation." action={<Btn onClick={() => go("studio")}>Open Studio</Btn>} /></Card> : (
        <div className="grid xl:grid-cols-4 gap-4">
          <Card className="xl:col-span-3" title="Comparison" actions={<><Tabs value={view} onChange={setView} tabs={[{ value: "side", label: "Side by side" }, { value: "slider", label: "Before / after" }]} />
            <Btn variant="ghost" icon={ZoomOut} onClick={() => setZoom(Math.max(1, zoom - 0.5))} title="Zoom out" /><Btn variant="ghost" icon={ZoomIn} onClick={() => setZoom(Math.min(4, zoom + 0.5))} title="Zoom in" /><Btn variant="ghost" icon={Maximize2} onClick={full} title="Full screen" /></>}>
            {sel && <div ref={box} className="bg-white overflow-auto max-h-[78vh]">
              {view === "side" ? <div className="grid grid-cols-2 gap-3"><figure><figcaption className="text-xs text-slate-500 mb-1">Original</figcaption><div className="overflow-auto"><img src={src.o} style={{ width: `${zoom * 100}%`, maxWidth: "none" }} className="rounded border" /></div></figure>
                <figure><figcaption className="text-xs text-slate-500 mb-1">Augmented #{sel.id}</figcaption><div className="overflow-auto"><img src={src.a} style={{ width: `${zoom * 100}%`, maxWidth: "none" }} className="rounded border" /></div></figure></div> :
                <div><div className="relative select-none overflow-auto"><div style={{ width: `${zoom * 100}%` }} className="relative"><img src={src.a} className="w-full block" /><img src={src.o} className="w-full block absolute inset-0" style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }} />
                  <div className="absolute top-0 bottom-0 w-0.5 bg-brand-500" style={{ left: `${split}%` }} /></div></div>
                  <input type="range" min={0} max={100} value={split} onChange={(e) => setSplit(+e.target.value)} className="mt-2" /><p className="text-xs text-slate-500 text-center">← original · augmented →</p></div>}
            </div>}
          </Card>
          <div className="space-y-4">
            {sel && <Card title={`Image #${sel.id}`} actions={<><Btn icon={Download} href={api.genDownload(sel.id)}>PNG</Btn><Btn variant="danger" icon={Trash2} onClick={remove} title="Delete" /></>}>
              <dl className="text-xs grid grid-cols-3 gap-y-1"><dt className="text-slate-500">Source</dt><dd className="col-span-2 truncate">#{sel.document_id} {sel.filename} p{sel.page}</dd><dt className="text-slate-500">Mode</dt><dd className="col-span-2">{sel.mode}{sel.preset ? ` / ${sel.preset}` : ""}</dd><dt className="text-slate-500">Seed</dt><dd className="col-span-2">{sel.seed}</dd>
                <dt className="text-slate-500">OCR CER/WER</dt><dd className="col-span-2">{sel.cer == null ? "not evaluated" : `${pct(sel.cer)} / ${pct(sel.wer)}`}</dd><dt className="text-slate-500">Created</dt><dd className="col-span-2">{sel.created_at.replace("T", " ")}</dd></dl>
              <p className="text-xs font-semibold text-slate-600 mt-3 mb-1">Augmentation details</p><div className="space-y-1">{Object.entries(sel.params).filter(([, v]: any) => Math.abs(v) > 1e-6).map(([k, v]: any) => (
                <div key={k} className="flex items-center gap-2 text-xs"><span className="w-28 truncate">{k.replace("_", " ")}</span><div className="flex-1 h-1.5 bg-slate-100 rounded"><div className="h-full bg-brand-500 rounded" style={{ width: `${Math.min(100, (Math.abs(v) / (k === "rotation" ? 15 : 1)) * 100)}%` }} /></div><span className="tabular-nums w-10 text-right">{v.toFixed(2)}</span></div>))}</div></Card>}
            <Card title={`Variations (${items.length})`}><div className="grid grid-cols-3 gap-2 max-h-[420px] overflow-auto">{items.map((g) => (
              <button key={g.id} onClick={() => { setSel(g); setZoom(1); }} className={`rounded-lg overflow-hidden border-2 ${sel?.id === g.id ? "border-brand-500" : "border-transparent hover:border-slate-300"}`} title={g.techniques.join(", ")}><img src={api.genImg(g.id, 200)} className="w-full aspect-[3/4] object-cover object-top" loading="lazy" /></button>))}</div></Card>
          </div></div>)}
    </Page>);
}
