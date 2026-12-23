import React, { useEffect, useMemo, useRef, useState } from "react";
import { Eye, Wand2, Shuffle } from "lucide-react";
import { api } from "../api"; import { Page, Card, Btn, Slider, Empty, Tabs, DocSelect, Select, Progress, useToast, useDocs, Badge } from "../components/ui";

export default function Studio({ go }: any) {
  const { docs, selected } = useDocs(); const toast = useToast();
  const [cat, setCat] = useState<any>(null); const [mode, setMode] = useState("custom");
  const [params, setParams] = useState<any>({}); const [single, setSingle] = useState("gaussian_blur"); const [preset, setPreset] = useState("old_legal");
  const [count, setCount] = useState(4); const [jitter, setJitter] = useState(0.25); const [seed, setSeed] = useState(7);
  const [batchDocs, setBatchDocs] = useState<number[]>([]); const [prev, setPrev] = useState<any>(null); const [busy, setBusy] = useState(false);
  const [auto, setAuto] = useState(true); const [prog, setProg] = useState<any>(null); const [rec, setRec] = useState<any>(null); const timer = useRef<any>();

  useEffect(() => { api.catalog().then((c) => { setCat(c); setParams(Object.fromEntries(c.techniques.map((t: any) => [t.key, 0]))); }).catch((e) => toast(e.message, "err")); }, []);
  const effective = useMemo(() => mode === "single" ? { [single]: params[single] || cat?.techniques.find((t: any) => t.key === single)?.default || 0 } : params, [mode, single, params, cat]);

  const doPreview = async () => {
    if (!selected) return; setBusy(true);
    try { const r = await api.preview({ document_id: selected, params: effective, preset: mode === "preset" ? preset : null, seed }); setPrev(r); } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  useEffect(() => { if (!auto || !selected || !cat || mode === "random") return; clearTimeout(timer.current); timer.current = setTimeout(doPreview, 450); return () => clearTimeout(timer.current); }, [JSON.stringify(effective), selected, mode, preset, seed, auto, cat]);

  const generate = async () => {
    const ids = batchDocs.length ? batchDocs : selected ? [selected] : []; if (!ids.length) return toast("Upload a document first", "err");
    setProg({ done: 0, total: 1 });
    try { const { job_id } = await api.generate({ document_ids: ids, mode: mode === "single" ? "single" : mode, preset: mode === "preset" ? preset : null, params: effective, count, jitter, seed });
      const res = await api.runJob(job_id, (done, total) => setProg({ done, total })); toast(`${res.generated_ids.length} images generated`); go("gallery"); }
    catch (e: any) { toast(e.message, "err"); } finally { setProg(null); }
  };
  const recommend = async () => { try { const a = await api.analyze(selected!); setRec(a.recommendations); } catch (e: any) { toast(e.message, "err"); } };
  const applyRec = () => { const p = { ...params }; rec.recommendations.forEach((r: any) => (p[r.technique] = r.suggested_intensity)); setParams(p); setMode("custom"); toast("Recommendations applied to sliders"); };

  if (!docs.length) return <Page title="Augmentation Studio"><Card><Empty title="Upload a document first" hint="The studio needs a source document to degrade." action={<Btn onClick={() => go("upload")}>Go to upload</Btn>} /></Card></Page>;
  const groups = ["Geometric", "Quality", "Realistic"];
  return (
    <Page title="Augmentation Studio" subtitle="Compose realistic scan degradations. Every slider changes the actual pixels; previews are rendered by the backend at reduced size.">
      <div className="grid xl:grid-cols-5 gap-4">
        <div className="xl:col-span-2 space-y-4">
          <Card><DocSelect />
            <div className="mt-3"><Tabs value={mode} onChange={setMode} tabs={[{ value: "custom", label: "Custom / combined" }, { value: "single", label: "Single technique" }, { value: "preset", label: "Preset" }, { value: "random", label: "Random" }]} /></div>
            {mode === "preset" && <div className="mt-3"><Select label="Realistic preset" value={preset} onChange={setPreset} options={cat?.presets.map((p: any) => ({ value: p.id, label: p.label })) || []} />
              <p className="text-xs text-slate-500 mt-1">{cat?.presets.find((p: any) => p.id === preset)?.description}</p></div>}
            {mode === "random" && <p className="mt-3 text-sm text-slate-600 flex gap-2"><Shuffle size={16} className="mt-0.5" />Each variation draws 3–6 random techniques with random intensities (seeded, so results are reproducible).</p>}
            {mode === "single" && cat && <div className="mt-3"><Select label="Technique" value={single} onChange={setSingle} options={cat.techniques.map((t: any) => ({ value: t.key, label: t.label }))} /></div>}
          </Card>
          {(mode === "custom" || mode === "single") && cat && <Card title="Customization panel" subtitle="Intensity 0 = off. Enable several for combined degradation.">
            <div className="space-y-5 max-h-[520px] overflow-auto pr-2">{groups.map((g) => { const ts = cat.techniques.filter((t: any) => t.group === g && (mode === "custom" || t.key === single));
              return ts.length ? (<div key={g}><p className="text-[11px] uppercase tracking-wide font-semibold text-slate-400 mb-2">{g === "Quality" ? "Image quality" : g === "Realistic" ? "Realistic document degradation" : "Geometric"}</p>
                <div className="space-y-3">{ts.map((t: any) => <Slider key={t.key} label={t.label} hint={t.description} min={t.min} max={t.max} step={t.max > 2 ? 0.5 : 0.01} value={params[t.key] ?? 0} onChange={(v: number) => setParams({ ...params, [t.key]: v })} />)}</div></div>) : null; })}</div>
            <div className="mt-3"><Btn variant="ghost" onClick={() => setParams(Object.fromEntries(cat.techniques.map((t: any) => [t.key, 0])))}>Reset all</Btn></div></Card>}
          <Card title="Generation" subtitle="Creates distinct seeded variations and stores parameters for the dataset.">
            <div className="grid grid-cols-3 gap-3"><label className="text-xs font-medium text-slate-600">Variations<input type="number" min={1} max={50} value={count} onChange={(e) => setCount(+e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-sm" /></label>
              <label className="text-xs font-medium text-slate-600">Seed<input type="number" value={seed} onChange={(e) => setSeed(+e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-sm" /></label>
              <label className="text-xs font-medium text-slate-600">Variation spread<input type="number" step={0.05} min={0} max={1} value={jitter} onChange={(e) => setJitter(+e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-sm" /></label></div>
            {docs.length > 1 && <details className="mt-3 text-sm"><summary className="cursor-pointer text-brand-600">Batch: apply to multiple documents ({batchDocs.length || "current only"})</summary>
              <div className="max-h-32 overflow-auto mt-2 space-y-1">{docs.map((d: any) => <label key={d.id} className="flex gap-2 text-xs"><input type="checkbox" checked={batchDocs.includes(d.id)} onChange={(e) => setBatchDocs(e.target.checked ? [...batchDocs, d.id] : batchDocs.filter((x) => x !== d.id))} />#{d.id} {d.filename} p{d.page}</label>)}</div></details>}
            <div className="mt-4 flex gap-2"><Btn icon={Wand2} loading={!!prog} onClick={generate}>Generate {count} variation{count > 1 ? "s" : ""}</Btn></div>
            {prog && <div className="mt-3"><Progress {...prog} /></div>}
          </Card>
        </div>
        <div className="xl:col-span-3 space-y-4">
          <Card title="Live preview" actions={<><label className="text-xs flex items-center gap-1.5 text-slate-600"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />Auto-update</label><Btn icon={Eye} variant="ghost" loading={busy} onClick={doPreview}>{mode === "random" ? "Preview a random draw" : "Update preview"}</Btn></>}>
            {!prev ? <Empty title="No preview yet" hint="Move a slider or press Update preview." /> : (<div className="grid sm:grid-cols-2 gap-3">
              <figure><figcaption className="text-xs text-slate-500 mb-1">Original</figcaption><img src={api.docImg(selected!, 900)} className="rounded-lg border border-slate-200 w-full" /></figure>
              <figure><figcaption className="text-xs text-slate-500 mb-1">Augmented <Badge>{(prev.info.layers || []).length} layers</Badge></figcaption><img src={prev.url} className="rounded-lg border border-slate-200 w-full" /></figure></div>)}
            {prev && <p className="text-xs text-slate-500 mt-2">Applied: {(prev.info.layers || []).join(", ") || "none"} · text generated by model: <b>no</b></p>}
          </Card>
          <Card title="Smart recommendations (heuristic)" subtitle="Rule-based analysis of brightness, contrast, blur, noise and skew. This is not a trained AI model." actions={<Btn variant="ghost" onClick={recommend}>Analyze document</Btn>}>
            {!rec ? <p className="text-sm text-slate-500">Analyze the selected document to see suggested techniques with explanations.</p> : (<>
              <p className="text-sm mb-2">Quality score <b>{rec.quality.quality_score}/100</b> (brightness {rec.quality.brightness}, contrast {rec.quality.contrast}, noise {rec.quality.noise_level}, skew {rec.quality.skew_deg}°)</p>
              <ul className="space-y-1.5 text-sm">{rec.recommendations.map((r: any) => <li key={r.technique} className="flex gap-2"><Badge tone="amber">heuristic</Badge><span><b>{cat?.techniques.find((t: any) => t.key === r.technique)?.label}</b> → {r.suggested_intensity}. {r.reason}</span></li>)}</ul>
              <div className="mt-3"><Btn onClick={applyRec}>Apply recommendations to sliders</Btn></div></>)}
          </Card>
        </div>
      </div>
    </Page>);
}
