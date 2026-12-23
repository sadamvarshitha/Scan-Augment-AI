import React, { useEffect, useState } from "react";
import { Sparkles, ShieldCheck } from "lucide-react";
import { api } from "../api"; import { Page, Card, Btn, Empty, DocSelect, Select, Progress, useToast, useDocs, Badge } from "../components/ui";

export default function Generative({ go }: any) {
  const { docs, selected } = useDocs(); const toast = useToast();
  const [cat, setCat] = useState<any>(null); const [paper, setPaper] = useState("cream"); const [backend, setBackend] = useState("procedural"); const [thumbs, setThumbs] = useState<any>({});
  const [active, setActive] = useState("old_legal"); const [info, setInfo] = useState<any>(null); const [prog, setProg] = useState<any>(null); const [count, setCount] = useState(3);
  useEffect(() => { api.catalog().then(setCat).catch((e) => toast(e.message, "err")); }, []);
  useEffect(() => { if (!cat || !selected) return; setThumbs({});
    cat.presets.forEach(async (p: any) => { try { const r = await api.preview({ document_id: selected, preset: p.id, seed: 3, paper_style: paper, backend }); setThumbs((t: any) => ({ ...t, [p.id]: r })); if (p.id === active) setInfo(r.info); } catch (e: any) {} }); }, [cat, selected, paper, backend]);
  const generate = async () => { setProg({ done: 0, total: 1 });
    try { const { job_id } = await api.generate({ document_ids: [selected], mode: "preset", preset: active, count, paper_style: paper, backend, jitter: 0.2 }); await api.runJob(job_id, (done, total) => setProg({ done, total })); toast("Generated"); go("gallery"); }
    catch (e: any) { toast(e.message, "err"); } finally { setProg(null); } };
  if (!docs.length) return <Page title="AI Image Generation"><Card><Empty title="Upload a document first" action={<Btn onClick={() => go("upload")}>Go to upload</Btn>} /></Card></Page>;
  const d = cat?.diffusion;
  return (
    <Page title="AI Image Generation" subtitle="Hybrid synthetic-scan generation: OpenCV/Pillow degradation + procedural paper synthesis (always available) + an optional diffusion model for paper texture only. Original text is never regenerated.">
      <div className="grid lg:grid-cols-4 gap-4">
        <Card title="Generation settings" className="lg:col-span-1"><div className="space-y-3"><DocSelect />
          <Select label="Paper stock" value={paper} onChange={setPaper} options={(cat?.paper_styles || []).map((p: string) => ({ value: p, label: p.replace("_", " ") }))} />
          <Select label="Texture backend" value={backend} onChange={setBackend} options={[{ value: "procedural", label: "Procedural (built in)" }, { value: "diffusion", label: "Diffusion (optional)", disabled: !d?.active }]} />
          <p className="text-xs text-slate-500">{d?.active ? "Diffusion model detected." : "Diffusion plug-in not active - the procedural fallback is used. See README → Optional diffusion."}</p>
          <label className="text-xs font-medium text-slate-600">Variations<input type="number" min={1} max={20} value={count} onChange={(e) => setCount(+e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-sm" /></label>
          <Btn icon={Sparkles} loading={!!prog} onClick={generate} className="w-full">Generate with “{cat?.presets.find((p: any) => p.id === active)?.label}”</Btn>{prog && <Progress {...prog} />}</div>
          {info && <div className="mt-4 text-xs rounded-xl bg-emerald-50 text-emerald-800 p-3 flex gap-2"><ShieldCheck size={16} className="shrink-0" /><span>Text protection: pipeline is multiplicative / geometric only. Model-generated text: <b>no</b>. {info.ink_retention != null && <>Ink retention {(info.ink_retention * 100).toFixed(1)}%.</>} Paper backend: {info.paper_backend}.</span></div>}</Card>
        <div className="lg:col-span-3 grid sm:grid-cols-2 xl:grid-cols-3 gap-4">{cat?.presets.map((p: any) => (
          <button key={p.id} onClick={() => { setActive(p.id); setInfo(thumbs[p.id]?.info); }} className={`text-left bg-white rounded-2xl border shadow-sm overflow-hidden transition ${active === p.id ? "border-brand-500 ring-2 ring-brand-100" : "border-slate-200 hover:border-slate-300"}`}>
            <div className="aspect-[3/4] bg-slate-100 overflow-hidden">{thumbs[p.id] ? <img src={thumbs[p.id].url} className="w-full h-full object-cover object-top" /> : <div className="h-full flex items-center justify-center text-xs text-slate-400">rendering…</div>}</div>
            <div className="p-3"><p className="font-medium text-sm">{p.label}</p><p className="text-xs text-slate-500 mt-0.5">{p.description}</p><div className="flex flex-wrap gap-1 mt-2">{Object.keys(p.params).slice(0, 5).map((k) => <Badge key={k}>{k.replace("_", " ")}</Badge>)}</div></div></button>))}</div>
      </div>
    </Page>);
}
