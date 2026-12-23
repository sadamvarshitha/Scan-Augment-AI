import React, { useEffect, useState } from "react";
import { ScanText, Save, Play, Copy, Download } from "lucide-react";
import { api, pct } from "../api"; import { Page, Card, Btn, Empty, DocSelect, Select, useToast, useDocs, Badge, Progress } from "../components/ui";

export default function OcrPage({ go }: any) {
  const { docs, selected, refresh } = useDocs(); const toast = useToast(); const doc = docs.find((d: any) => d.id === selected);
  const [status, setStatus] = useState<any>(null); const [engine, setEngine] = useState("tesseract_smart"); const [gens, setGens] = useState<any[]>([]);
  const [target, setTarget] = useState<{ kind: string; id: number }>({ kind: "document", id: 0 }); const [results, setResults] = useState<any[]>([]); const [gt, setGt] = useState(""); const [busy, setBusy] = useState(false); const [prog, setProg] = useState<any>(null);
  useEffect(() => { api.health().then((h) => setStatus(h.ocr)); }, []);
  useEffect(() => { if (!selected) return; setTarget({ kind: "document", id: selected }); setGt(doc?.ground_truth || ""); api.generated(selected).then(setGens); }, [selected, doc?.ground_truth]);
  const loadRes = () => target.id && api.ocrResults(target.kind, target.id).then(setResults);
  useEffect(() => { loadRes(); }, [target.kind, target.id]);
  const run = async (engines: string[], t = target) => { setBusy(true); try { for (const e of engines) await api.ocr(t.kind, t.id, e); await loadRes(); await api.generated(selected!).then(setGens); toast("OCR finished"); } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); } };
  const runAll = async () => { setProg({ done: 0, total: gens.length }); try { for (let i = 0; i < gens.length; i++) { await api.ocr("generated", gens[i].id, engine); setProg({ done: i + 1, total: gens.length }); } toast("OCR finished for all variants"); setGens(await api.generated(selected!)); await loadRes(); } catch (e: any) { toast(e.message, "err"); } finally { setProg(null); } };
  const saveGT = async () => { try { await api.setGT(selected!, gt); await refresh(); toast("Reference text saved"); } catch (e: any) { toast(e.message, "err"); } };
  if (!docs.length) return <Page title="OCR Testing"><Card><Empty title="Upload a document first" action={<Btn onClick={() => go("upload")}>Go to upload</Btn>} /></Card></Page>;
  const avail = (status?.engines || []).map((e: any) => ({ value: e.id, label: e.label + (e.available ? "" : " - not installed"), disabled: !e.available }));
  return (
    <Page title="OCR Testing" subtitle="Real OCR (Tesseract; PaddleOCR if installed). CER/WER are computed only against verified reference text - otherwise you get OCR output with no accuracy claim.">
      {status && !status.tesseract && <div className="rounded-xl border border-amber-200 bg-amber-50 text-amber-800 text-sm p-3">{status.help}</div>}
      <div className="grid xl:grid-cols-3 gap-4">
        <div className="space-y-4">
          <Card title="Source & engine"><div className="space-y-3"><DocSelect /><Select label="OCR engine" value={engine} onChange={setEngine} options={avail.length ? avail : [{ value: "tesseract_smart", label: "Tesseract SMART" }]} />
            <div className="grid gap-2"><Btn icon={ScanText} loading={busy} onClick={() => run([engine], { kind: "document", id: selected! })}>Run OCR on original</Btn>
              <Btn variant="ghost" icon={Play} loading={!!prog} onClick={runAll} disabled={!gens.length}>Run OCR on all {gens.length} variants</Btn></div>{prog && <Progress {...prog} />}
            <Btn variant="ghost" loading={busy} onClick={() => run(avail.filter((a: any) => !a.disabled).map((a: any) => a.value))} disabled={!target.id}>Compare all installed engines on selection</Btn></div></Card>
          <Card title="Ground-truth (reference) text" subtitle={doc?.ground_truth_verified ? "Verified reference present - CER/WER will be computed." : "No verified reference. Use Ground Truth to add and verify the exact text."}>
            <textarea value={gt} onChange={(e) => setGt(e.target.value)} rows={8} className="w-full rounded-lg border border-slate-300 p-2 text-xs font-mono" placeholder="Paste reference text…" /><div className="mt-2"><Btn icon={Save} variant="ghost" onClick={saveGT}>Save reference text</Btn></div></Card>
          <Card title="Select image to inspect"><div className="space-y-1 max-h-56 overflow-auto text-sm">
            <button onClick={() => setTarget({ kind: "document", id: selected! })} className={`w-full text-left px-2 py-1.5 rounded ${target.kind === "document" ? "bg-brand-50" : "hover:bg-slate-50"}`}>Original</button>
            {gens.map((g) => <button key={g.id} onClick={() => setTarget({ kind: "generated", id: g.id })} className={`w-full flex justify-between px-2 py-1.5 rounded ${target.kind === "generated" && target.id === g.id ? "bg-brand-50" : "hover:bg-slate-50"}`}><span>Variant #{g.id} <span className="text-xs text-slate-400">{g.label}</span></span><span className="text-xs">{g.cer == null ? "" : `CER ${pct(g.cer)}`}</span></button>)}</div></Card>
        </div>
        <div className="xl:col-span-2 space-y-4">
          <Card title="Image"><img src={target.kind === "document" ? api.docImg(target.id, 700) : api.genImg(target.id, 700)} className="max-h-72 mx-auto rounded border" /></Card>
          {results.length === 0 ? <Card><Empty title="No OCR results for this image yet" hint="Run OCR to extract text." /></Card> : results.map((r) => (
            <Card key={r.id} title={r.engine} subtitle={`mean confidence ${r.confidence ?? "n/a"} · ${r.created_at.replace("T", " ")}`} actions={r.cer != null ? <><Badge tone="green">CER {pct(r.cer)}</Badge><Badge tone="green">WER {pct(r.wer)}</Badge></> : <Badge tone="amber">no reference - no accuracy</Badge>}>
              <ResultBody r={r} onUseAsRef={(t: string) => { setGt(t); toast("Copied into the reference box - correct it, then click Save reference text"); }} /></Card>))}
        </div></div>
    </Page>);
}

function dl(name: string, text: string, type = "text/plain") { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click(); URL.revokeObjectURL(a.href); }

function ResultBody({ r, onUseAsRef }: any) {
  const [txt, setTxt] = useState<string>(r.text || ""); useEffect(() => setTxt(r.text || ""), [r.id, r.text]);
  const d = r.details ? JSON.parse(r.details) : {}; const o = d.ocr || {};
  return (<div className="space-y-2">
    {(o.warnings || []).map((w: string, i: number) => <div key={i} className="rounded-lg border border-amber-200 bg-amber-50 text-amber-800 text-xs p-2">{w}</div>)}
    {o.chosen && <p className="text-xs text-slate-500">Best of {o.candidates_tried} OCR attempts: {o.chosen.variant} image, page-segmentation mode {o.chosen.psm}{o.chosen.rotated_degrees ? `, page rotated ${o.chosen.rotated_degrees}°` : ""}. Text comes only from the OCR engine.</p>}
    {d.cer_detail && <p className="text-xs text-slate-500">CER: S{d.cer_detail.substitutions} D{d.cer_detail.deletions} I{d.cer_detail.insertions} over {d.cer_detail.reference_length} chars · WER: S{d.wer_detail.substitutions} D{d.wer_detail.deletions} I{d.wer_detail.insertions} over {d.wer_detail.reference_length} words</p>}
    <textarea value={txt} onChange={(e) => setTxt(e.target.value)} rows={10} className="w-full rounded-lg border border-slate-300 bg-slate-50 p-3 text-xs font-mono" placeholder="(no text recognised)" />
    <div className="flex flex-wrap gap-2">
      <Btn variant="ghost" icon={Copy} onClick={() => navigator.clipboard.writeText(txt)}>Copy</Btn>
      <Btn variant="ghost" icon={Download} onClick={() => dl("ocr_text.txt", txt)}>TXT</Btn>
      <Btn variant="ghost" icon={Download} onClick={() => dl("ocr_result.json", JSON.stringify({ engine: r.engine, confidence: r.confidence, text: txt, ocr: o }, null, 2), "application/json")}>JSON</Btn>
      <Btn variant="ghost" icon={Save} onClick={() => onUseAsRef(txt)}>Use as reference text</Btn>
    </div></div>);
}
