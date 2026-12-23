import React, { useEffect, useState } from "react";
import { FileText, Download, Trash2 } from "lucide-react";
import { api } from "../api"; import { Page, Card, Btn, Empty, DocSelect, useToast, useDocs } from "../components/ui";

export default function Reports({ go }: any) {
  const { docs, selected } = useDocs(); const toast = useToast(); const [ex, setEx] = useState<any[]>([]); const [busy, setBusy] = useState(false); const [title, setTitle] = useState("");
  const load = () => api.exports("report").then(setEx); useEffect(() => { load(); }, []);
  const make = async () => { setBusy(true); try { await api.report({ document_id: selected, title: title || undefined }); toast("Report generated"); load(); } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); } };
  return (
    <Page title="Reports" subtitle="Download a PDF experiment report: original, augmented previews, techniques and parameters, extracted OCR text, CER/WER (only where reference text exists), charts and a summary.">
      <div className="grid lg:grid-cols-3 gap-4"><Card title="New report">{docs.length === 0 ? <Empty title="Upload a document first" action={<Btn onClick={() => go("upload")}>Upload</Btn>} /> : <div className="space-y-3"><DocSelect />
        <label className="block text-xs font-medium text-slate-600">Report title (optional)<input value={title} onChange={(e) => setTitle(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" /></label>
        <Btn icon={FileText} loading={busy} onClick={make}>Generate PDF report</Btn><p className="text-xs text-slate-500">Tip: run OCR on the original and variants first so the report contains OCR text and metrics. Up to 24 variants are included.</p></div>}</Card>
        <Card title="Generated reports" className="lg:col-span-2">{ex.length === 0 ? <Empty title="No reports yet" /> : <ul className="divide-y divide-slate-100">{ex.map((e) => <li key={e.id} className="py-2 flex items-center justify-between text-sm"><span>{e.filename}<span className="text-xs text-slate-400"> · {e.created_at.replace("T", " ")}</span></span>
          <span className="flex gap-2"><Btn icon={Download} href={api.exportUrl(e.id)}>Download</Btn><Btn variant="danger" icon={Trash2} onClick={async () => { await api.delExport(e.id); load(); }} /></span></li>)}</ul>}</Card></div>
    </Page>);
}
