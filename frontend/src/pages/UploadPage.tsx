import React, { useRef, useState } from "react";
import { UploadCloud, FileText, Trash2, FilePlus2, Activity } from "lucide-react";
import { api } from "../api"; import { Page, Card, Btn, Empty, useToast, useDocs, Badge, Select } from "../components/ui";

export default function UploadPage() {
  const { docs, refresh, selected, select } = useDocs(); const toast = useToast();
  const [drag, setDrag] = useState(false); const [busy, setBusy] = useState(false); const [errors, setErrors] = useState<any[]>([]);
  const [analysis, setAnalysis] = useState<any>(null); const [search,setSearch]=useState(""); const [view, setView] = useState<"original" | "processed">("original"); const [kind, setKind] = useState("lease");
  const input = useRef<HTMLInputElement>(null);

  const send = async (files: File[]) => {
    if (!files.length) return; setBusy(true); setErrors([]);
    try { const r = await api.upload(files); setErrors(r.errors); await refresh();
      if (r.documents.length) { select(r.documents[0].id); toast(`${r.documents.length} page(s) added`); } else toast("No files were accepted", "err"); }
    catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  const doc = docs.find((d: any) => d.id === selected);
  const analyze = async () => { if (!doc) return; try { setAnalysis(await api.analyze(doc.id)); } catch (e: any) { toast(e.message, "err"); } };
  const q = analysis?.preprocessing?.quality;

  return (
    <Page title="Upload Documents" subtitle="JPG, PNG or PDF. Multi-page PDFs are split into one document per page. Files are validated by extension, signature and size and never executed.">
      <Card>
        <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={(e) => { e.preventDefault(); setDrag(false); send(Array.from(e.dataTransfer.files)); }}
          className={`border-2 border-dashed rounded-2xl p-10 text-center transition ${drag ? "border-brand-500 bg-brand-50" : "border-slate-300"}`}>
          <UploadCloud className="mx-auto text-brand-500" size={40} /><p className="mt-3 font-medium text-slate-800">Drag & drop legal documents here</p>
          <p className="text-sm text-slate-500">or</p>
          <div className="mt-2 flex justify-center gap-2 flex-wrap"><Btn loading={busy} onClick={() => input.current?.click()}>Browse files</Btn>
            <input ref={input} type="file" multiple accept=".jpg,.jpeg,.png,.pdf" hidden onChange={(e) => { send(Array.from(e.target.files || [])); e.target.value = ""; }} /></div>
          <div className="mt-4 flex justify-center items-end gap-2 flex-wrap text-left"><div className="w-56"><Select label="No document? Generate a safe sample" value={kind} onChange={setKind} options={[{ value: "lease", label: "Residential lease" }, { value: "nda", label: "Non-disclosure agreement" }, { value: "affidavit", label: "Affidavit of service" }]} /></div>
            <Btn variant="ghost" icon={FilePlus2} onClick={async () => { try { const d = await api.sample(kind); await refresh(); select(d.id); toast("Sample generated (with exact ground-truth text)"); } catch (e: any) { toast(e.message, "err"); } }}>Generate sample</Btn></div>
        </div>
        {errors.length > 0 && <ul className="mt-4 space-y-1 text-sm text-red-600">{errors.map((e, i) => <li key={i}>• {e.error}</li>)}</ul>}
      </Card>

      <div className="grid lg:grid-cols-5 gap-4">
        <Card title={`Document Library (${docs.length})`} className="lg:col-span-2">
          <input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search filename or format" className="mb-3 w-full rounded-lg border px-3 py-2 text-sm"/>
          {docs.length === 0 ? <Empty title="Nothing uploaded yet" hint="Upload a file or generate a sample document." /> :
            <ul className="space-y-1 max-h-[480px] overflow-auto">{docs.filter((d:any)=>`${d.filename} ${d.fmt} ${d.page}`.toLowerCase().includes(search.toLowerCase())).map((d: any) => (
              <li key={d.id} className={`flex items-center gap-3 p-2 rounded-xl cursor-pointer ${selected === d.id ? "bg-brand-50 ring-1 ring-brand-100" : "hover:bg-slate-50"}`} onClick={() => { select(d.id); setAnalysis(null); }}>
                <img src={api.docImg(d.id, 80)} className="w-10 h-14 object-cover rounded border border-slate-200 bg-white" />
                <div className="min-w-0 flex-1"><p className="text-sm font-medium truncate">{d.filename}</p><p className="text-xs text-slate-500">page {d.page} · {d.width}×{d.height} · {d.generated_count} variants</p>
                  {d.ground_truth && <Badge tone="green">ground truth</Badge>}</div>
                <button title="Delete document and all its results" className="text-slate-400 hover:text-red-600" onClick={async (e) => { e.stopPropagation(); if (confirm("Delete this document and everything generated from it?")) { await api.delDoc(d.id); await refresh(); toast("Deleted"); } }}><Trash2 size={16} /></button></li>))}</ul>}
        </Card>
        <Card className="lg:col-span-3" title="Preview & analysis" actions={doc && <><Btn variant="ghost" onClick={() => setView(view === "original" ? "processed" : "original")}>{view === "original" ? "Show preprocessed" : "Show original"}</Btn><Btn icon={Activity} onClick={analyze}>Analyze</Btn></>}>
          {!doc ? <Empty title="Select a document" /> : (<div className="grid md:grid-cols-2 gap-4">
            <img src={api.docImg(doc.id, 900, view === "processed")} className="w-full rounded-lg border border-slate-200" />
            <div className="text-sm space-y-3">
              <dl className="grid grid-cols-2 gap-x-3 gap-y-1"><dt className="text-slate-500">File</dt><dd className="truncate">{doc.filename}</dd><dt className="text-slate-500">Format</dt><dd className="uppercase">{doc.fmt}</dd><dt className="text-slate-500">Page</dt><dd>{doc.page}</dd>
                <dt className="text-slate-500">Size</dt><dd>{doc.width}×{doc.height}px</dd><dt className="text-slate-500">File size</dt><dd>{doc.size_bytes ? (doc.size_bytes / 1024).toFixed(0) + " KB" : "generated"}</dd><dt className="text-slate-500">Uploaded</dt><dd>{doc.created_at.replace("T", " ")}</dd></dl>
              {!analysis ? <p className="text-slate-500">Click <b>Analyze</b> for skew, orientation, boundary and quality assessment.</p> : (<div className="space-y-2">
                <p className="font-medium">Quality score <span className="text-brand-600 text-lg">{q.quality_score}/100</span></p>
                <ul className="text-xs text-slate-600 space-y-0.5"><li>Brightness {q.brightness} · Contrast range {q.contrast}</li><li>Sharpness (Laplacian var) {q.sharpness_laplacian_var} · Noise {q.noise_level}</li><li>Skew {q.skew_deg}° (confidence {q.skew_confidence})</li>
                  <li>Layout {analysis.preprocessing.orientation.layout}, text {analysis.preprocessing.orientation.text_direction}</li>
                  <li>Sheet boundary: {analysis.preprocessing.boundary.found ? `detected (${(analysis.preprocessing.boundary.coverage * 100).toFixed(0)}% of image)` : "not found"}</li></ul>
                <p className="text-[11px] text-slate-400">Steps: {analysis.preprocessing.steps.join(" → ")}. {q.method}.</p></div>)}</div></div>)}
        </Card>
      </div>
    </Page>);
}
