import React, { useEffect, useState } from "react";
import { Trash2, CheckCircle2, XCircle } from "lucide-react";
import { api } from "../api"; import { Page, Card, Btn, Badge, useToast, useDocs } from "../components/ui";

export default function SettingsPage() {
  const toast = useToast(); const { refresh } = useDocs(); const [s, setS] = useState<any>(null); const [h, setH] = useState<any>(null);
  useEffect(() => { api.settings().then(setS); api.health().then(setH); }, []);
  if (!s) return <Page title="Settings"><p>Loading…</p></Page>;
  const num = (k: string, label: string, min = 1, max = 100) => (<label className="block text-xs font-medium text-slate-600">{label}<input type="number" min={min} max={max} value={s[k]} onChange={(e) => setS({ ...s, [k]: +e.target.value })} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" /></label>);
  const Row = ({ ok, label }: any) => <li className="flex items-center gap-2 text-sm">{ok ? <CheckCircle2 size={16} className="text-emerald-600" /> : <XCircle size={16} className="text-slate-400" />}{label}</li>;
  return (
    <Page title="Settings" subtitle="Local configuration and privacy controls.">
      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Processing"><div className="grid gap-3">{num("max_upload_mb", "Max upload size (MB)", 1, 100)}{num("default_variations", "Default variations", 1, 50)}{num("preview_max_side", "Preview max side (px)", 400, 2000)}
          <label className="block text-xs font-medium text-slate-600">OCR language (Tesseract code)<input value={s.ocr_language} onChange={(e) => setS({ ...s, ocr_language: e.target.value })} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" /></label>
          <Btn onClick={async () => { try { setS(await api.saveSettings(s)); toast("Settings saved"); } catch (e: any) { toast(e.message, "err"); } }}>Save settings</Btn></div></Card>
        <Card title="System status"><ul className="space-y-2"><Row ok={h?.ocr.tesseract} label={`Tesseract OCR ${h?.ocr.tesseract_version || "(not installed)"}`} /><Row ok={h?.ocr.paddleocr} label="PaddleOCR (optional)" /><Row ok={h?.diffusion.active} label="Diffusion texture model (optional)" /></ul>
          {h && !h.ocr.tesseract && <p className="text-xs text-amber-700 mt-3">{h.ocr.help}</p>}
          <p className="text-xs text-slate-500 mt-4"><Badge tone="green">Privacy</Badge> All processing is local. No document is sent to an external API. External-API consent flag: <b>{String(s.external_api_consent)}</b> (no feature uses one).</p></Card>
        <Card title="Danger zone" subtitle="Delete uploaded files, generated images, OCR results, exports and history."><Btn variant="danger" icon={Trash2} onClick={async () => { if (confirm("Permanently delete ALL documents, generated images, results and exports?")) { await api.purge(); await refresh(); toast("All data deleted"); } }}>Delete all data</Btn></Card>
      </div>
    </Page>);
}
