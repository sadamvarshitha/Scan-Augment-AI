import React, { useEffect, useState } from "react";
import { PackageOpen, Download, Trash2 } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api"; import { Page, Card, Btn, Empty, Stat, useToast, useDocs } from "../components/ui";
import { Images, FileText, CheckCircle2 } from "lucide-react";

export default function DatasetPage({ go }: any) {
  const { docs } = useDocs(); const toast = useToast(); const [s, setS] = useState<any>(null); const [ex, setEx] = useState<any[]>([]); const [sel, setSel] = useState<number[]>([]); const [busy, setBusy] = useState(false); const [splits,setSplits]=useState({train:70,validation:15,test:15});
  const load = () => { api.datasetStats().then(setS); api.exports("dataset").then(setEx); }; useEffect(load, []);
  const build = async () => { setBusy(true); try { const e = await api.buildDataset({ document_ids: sel.length ? sel : null, ...splits }); toast(`Dataset ZIP ready (${JSON.parse(e.meta).images} images)`); load(); } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); } };
  return (
    <Page title="Dataset Generator" subtitle="Export verified references only. Train, validation, and test assignment is by source document to prevent leakage.">
      {s && <div className="grid sm:grid-cols-3 gap-4"><Stat icon={Images} label="Augmented images" value={s.images} /><Stat icon={FileText} label="Source documents" value={s.source_documents} /><Stat icon={CheckCircle2} label="Sources with ground truth" value={s.with_ground_truth} /></div>}
      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="Build dataset" subtitle="Generate more images in the Studio, then export.">
          {s?.images === 0 ? <Empty title="Nothing to export" hint="Generate augmentations first." action={<Btn onClick={() => go("studio")}>Open Studio</Btn>} /> : <>
            <p className="text-xs text-slate-500 mb-2">Include documents (none selected = all):</p><div className="max-h-40 overflow-auto space-y-1 mb-3">{docs.filter((d: any) => d.generated_count > 0).map((d: any) => <label key={d.id} className="flex gap-2 text-xs"><input type="checkbox" checked={sel.includes(d.id)} onChange={(e) => setSel(e.target.checked ? [...sel, d.id] : sel.filter((x) => x !== d.id))} />#{d.id} {d.filename} p{d.page} ({d.generated_count})</label>)}</div>
            <div className="my-3 grid grid-cols-3 gap-2">{(["train","validation","test"] as const).map(k=><label key={k} className="text-xs capitalize">{k} %<input type="number" min="0" max="100" value={splits[k]} onChange={e=>setSplits({...splits,[k]:Number(e.target.value)})} className="mt-1 w-full rounded border px-2 py-1"/></label>)}</div><p className="mb-2 text-xs text-slate-500">Totals must equal 100%. Splits are assigned by source document.</p><Btn icon={PackageOpen} loading={busy} onClick={build}>Build ZIP</Btn></>}</Card>
        <Card title="Technique distribution" className="lg:col-span-2">{s?.technique_counts?.length ? <ResponsiveContainer width="100%" height={260}><BarChart data={s.technique_counts} margin={{ bottom: 40 }}><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" /><XAxis dataKey="name" angle={-35} textAnchor="end" interval={0} tick={{ fontSize: 10 }} height={70} /><YAxis allowDecimals={false} /><Tooltip /><Bar dataKey="count" fill="#2563EB" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer> : <Empty title="No statistics yet" />}</Card></div>
      <Card title="Exported datasets">{ex.length === 0 ? <Empty title="No datasets exported yet" /> : <ul className="divide-y divide-slate-100">{ex.map((e) => <li key={e.id} className="py-2 flex items-center justify-between gap-3 text-sm"><span>{e.filename} <span className="text-xs text-slate-400">· {JSON.parse(e.meta).images} images · {e.created_at.replace("T", " ")}</span></span>
        <span className="flex gap-2"><Btn icon={Download} href={api.exportUrl(e.id)}>Download</Btn><Btn variant="danger" icon={Trash2} onClick={async () => { await api.delExport(e.id); load(); }} /></span></li>)}</ul>}</Card>
    </Page>);
}
