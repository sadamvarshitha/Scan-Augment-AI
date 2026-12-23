import React, { useEffect, useState } from "react";
import { FileText, Images, Wand2, Layers, ScanText, Upload, SlidersHorizontal, PackageOpen, AlertTriangle } from "lucide-react";
import { api, pct } from "../api"; import { Page, Card, Stat, Btn, Empty } from "../components/ui";

export default function Dashboard({ go }: any) {
  const [d, setD] = useState<any>(null); const [err, setErr] = useState("");
  useEffect(() => { api.dashboard().then(setD).catch((e) => setErr(e.message)); }, []);
  if (err) return <Page title="Dashboard"><Card><Empty icon={AlertTriangle} title="Cannot reach the backend" hint={`${err}. Start it with: uvicorn app.main:app --port 8000 (see README).`} /></Card></Page>;
  if (!d) return <Page title="Dashboard"><p className="text-slate-500">Loading…</p></Page>;
  return (
    <Page title="Dashboard" subtitle="Generate realistic degraded versions of clean scanned legal documents, then measure how OCR copes. All figures below are computed from your own data.">
      {!d.ocr_available && <div className="rounded-xl border border-amber-200 bg-amber-50 text-amber-800 text-sm p-3">Tesseract OCR was not detected. Install it (see README → OCR setup) to enable OCR testing and CER/WER.</div>}
      <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
        <Stat icon={FileText} label="Documents uploaded (pages)" value={d.documents} />
        <Stat icon={Images} label="Augmented images generated" value={d.generated} />
        <Stat icon={Wand2} label="Augmentation techniques" value={d.techniques} sub={`${d.presets} realistic presets`} />
        <Stat icon={Layers} label="Processed batches" value={d.batches} />
        <Stat icon={ScanText} label="OCR runs" value={d.ocr_runs} sub={`${d.ocr_evaluated} evaluated against reference text`} />
        <Stat icon={ScanText} label="Mean CER / WER (evaluated runs)" value={d.ocr_evaluated ? `${pct(d.mean_cer)} / ${pct(d.mean_wer)}` : "n/a"} sub={d.ocr_evaluated ? "from runs that have reference text" : "needs reference text + OCR runs"} />
      </div>
      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="Recent processing history" className="lg:col-span-2">
          {d.history.length === 0 ? <Empty title="No activity yet" hint="Upload a document or generate a sample to begin." /> :
            <ul className="divide-y divide-slate-100 text-sm">{d.history.map((h: any) => (<li key={h.id} className="py-2 flex justify-between gap-3"><span><b className="text-navy-800 capitalize">{h.event}</b> · {h.detail}</span><span className="text-xs text-slate-400 shrink-0">{h.created_at.replace("T", " ")}</span></li>))}</ul>}</Card>
        <Card title="Quick actions"><div className="grid gap-2">
          <Btn icon={Upload} onClick={() => go("upload")}>Upload documents</Btn>
          <Btn icon={SlidersHorizontal} variant="ghost" onClick={() => go("studio")}>Open Augmentation Studio</Btn>
          <Btn icon={ScanText} variant="ghost" onClick={() => go("ocr")}>Run OCR test</Btn>
          <Btn icon={PackageOpen} variant="ghost" onClick={() => go("dataset")}>Export dataset</Btn></div></Card>
      </div>
    </Page>);
}
