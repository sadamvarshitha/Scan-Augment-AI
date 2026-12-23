import React, { useEffect, useState } from "react";
import { api } from "../api";
import { Page, Card, Btn, DocSelect, useDocs, Empty } from "../components/ui";
import { Save, RefreshCw } from "lucide-react";

function displayOps(segments: any[] = []) {
  const types: Record<string, string> = { equal: "same", replace: "replace", delete: "missing", insert: "extra" };
  return segments.map((segment) => ({
    type: types[segment.tag] || "same",
    r: segment.reference || "",
    h: segment.prediction || "",
  }));
}

export default function ErrorHighlighting({ go }: any) {
  const { selected, docs } = useDocs();
  const [gt, setGt] = useState("");
  const [rs, setRs] = useState<any[]>([]);
  const [rid, setRid] = useState<number | null>(null);
  const [pred, setPred] = useState("");
  const [msg, setMsg] = useState("");
  const [ops, setOps] = useState<any[]>([]);
  const [wops, setWops] = useState<any[]>([]);
  const [aligning, setAligning] = useState(false);
  const [alignError, setAlignError] = useState("");

  useEffect(() => {
    let live = true;
    if (!selected) {
      setGt(""); setRs([]); setRid(null); setPred(""); setMsg("");
      return () => { live = false; };
    }
    setGt(""); setRs([]); setRid(null); setPred(""); setMsg("");
    Promise.all([api.doc(selected), api.ocrResults("document", selected)])
      .then(([doc, results]: any[]) => {
        if (!live) return;
        const verified = Boolean(doc.ground_truth_verified && doc.ground_truth);
        setGt(verified ? doc.ground_truth : "");
        setRs(results);
        setRid(results[0]?.id || null);
        setPred(results[0]?.text || "");
        setMsg(verified ? "" : doc.ground_truth?.trim()
          ? "Reference text is saved but not verified. Verify it in Ground Truth to enable alignment."
          : "No reference text is saved. Add and verify reference text in Ground Truth to enable alignment.");
      })
      .catch((error: any) => { if (live) setMsg(error.message); });
    return () => { live = false; };
  }, [selected]);

  useEffect(() => {
    if (!gt) {
      setOps([]); setWops([]); setAlignError(""); setAligning(false);
      return;
    }
    let live = true;
    const timer = window.setTimeout(async () => {
      setAligning(true); setAlignError("");
      try {
        const result = await api.align(gt, pred);
        if (live) {
          setOps(displayOps(result.characters));
          setWops(displayOps(result.words));
        }
      } catch (error: any) {
        if (live) setAlignError(error.message || "Could not calculate text alignment.");
      } finally {
        if (live) setAligning(false);
      }
    }, 180);
    return () => { live = false; window.clearTimeout(timer); };
  }, [gt, pred]);

  const save = async () => {
    if (!rid) return;
    try {
      const row = await api.correctOcr(rid, pred);
      setRs((current) => current.map((item) => item.id === rid ? row : item));
      setMsg("Corrected OCR output saved.");
    } catch (error: any) { setMsg(error.message); }
  };

  const refreshResults = async () => {
    if (!selected) return;
    try {
      const results = await api.ocrResults("document", selected);
      setRs(results); setRid(results[0]?.id || null); setPred(results[0]?.text || "");
      setMsg(results.length ? "OCR results refreshed." : "No OCR results for this document. Run OCR Testing first.");
    } catch (error: any) { setMsg(error.message); }
  };

  return <Page title="OCR Error Highlighting" subtitle="Compare verified reference and predicted text. Red indicates missing OCR text, green indicates extra OCR text, and amber marks substitutions.">
    <Card><DocSelect /></Card>
    {!docs.length ? <Card><Empty title="Upload a document first" /></Card> : !gt ? <Card>
      <p className="text-amber-700">{msg || "Verified ground truth is required for alignment."}</p>
      <Btn className="mt-3" onClick={() => go?.("groundtruth")}>Open Ground Truth</Btn>
    </Card> : <>
      <Card title="OCR result">
        <div className="flex flex-wrap items-center gap-3">
          <select value={rid || ""} onChange={(event) => {
            const id = Number(event.target.value);
            setRid(id || null); setPred(rs.find((item) => item.id === id)?.text || "");
          }} className="rounded-lg border p-2" disabled={!rs.length}>
            {!rs.length && <option value="">No OCR results</option>}
            {rs.map((result) => <option key={result.id} value={result.id}>{result.engine} · #{result.id}</option>)}
          </select>
          <Btn icon={RefreshCw} variant="ghost" onClick={refreshResults}>Refresh</Btn>
          {!rs.length && <span className="text-sm text-amber-700">Run OCR Testing on this document to create a prediction.</span>}
        </div>
        {msg && <p className="mt-2 text-sm text-slate-600">{msg}</p>}
      </Card>
      {alignError && <p role="alert" className="text-sm text-red-700">{alignError}</p>}
      {aligning && <p className="text-sm text-slate-500">Updating highlights…</p>}
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Verified reference"><pre className="whitespace-pre-wrap text-sm leading-6">{gt}</pre></Card>
        <Card title="Predicted text">
          <textarea value={pred} onChange={(event) => setPred(event.target.value)} rows={16} className="w-full rounded-lg border p-3 font-mono text-sm leading-6" />
          <Btn className="mt-3" icon={Save} onClick={save} disabled={!rid}>Save corrected OCR</Btn>
        </Card>
      </div>
      <Card title="Character alignment"><div className="grid gap-4 md:grid-cols-2">
        <div><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Reference</p><pre className="whitespace-pre-wrap break-words text-sm leading-7">{ops.map((op, index) => <mark key={index} className={op.type === "missing" ? "bg-red-200" : op.type === "replace" ? "bg-amber-200" : "bg-transparent"}>{op.r}</mark>)}</pre></div>
        <div><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Prediction</p><pre className="whitespace-pre-wrap break-words text-sm leading-7">{ops.map((op, index) => <mark key={index} className={op.type === "extra" ? "bg-emerald-200" : op.type === "replace" ? "bg-amber-200" : "bg-transparent"}>{op.h}</mark>)}</pre></div>
      </div></Card>
      <Card title="Word alignment"><div className="grid gap-4 md:grid-cols-2">
        <div><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Reference</p><pre className="whitespace-pre-wrap break-words text-sm leading-7">{wops.map((op, index) => <mark key={index} className={op.type === "missing" ? "bg-red-200" : op.type === "replace" ? "bg-amber-200" : "bg-transparent"}>{op.r}</mark>)}</pre></div>
        <div><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Prediction</p><pre className="whitespace-pre-wrap break-words text-sm leading-7">{wops.map((op, index) => <mark key={index} className={op.type === "extra" ? "bg-emerald-200" : op.type === "replace" ? "bg-amber-200" : "bg-transparent"}>{op.h}</mark>)}</pre></div>
      </div></Card>
    </>}
  </Page>;
}