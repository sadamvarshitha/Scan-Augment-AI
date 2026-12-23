import React, { useEffect, useState } from "react";
import { BarChart3, FlaskConical } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, pct } from "../api"; import { Page, Card, Btn, Empty, DocSelect, useToast, useDocs, Progress } from "../components/ui";

const Chart = ({ data, x = "name", h = 300 }: any) => (<ResponsiveContainer width="100%" height={h}><BarChart data={data} margin={{ left: 0, right: 10, bottom: 50 }}><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
  <XAxis dataKey={x} angle={-35} textAnchor="end" interval={0} tick={{ fontSize: 11 }} height={70} /><YAxis tickFormatter={(v) => v + "%"} tick={{ fontSize: 11 }} /><Tooltip formatter={(v: any) => Number(v).toFixed(2) + "%"} /><Legend verticalAlign="top" />
  <Bar dataKey="cer" name="CER %" fill="#1D4ED8" radius={[4, 4, 0, 0]} /><Bar dataKey="wer" name="WER %" fill="#93C5FD" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer>);
const scale = (rows: any[], map: (r: any) => any) => rows.map((r) => ({ ...map(r) }));

export default function Analytics({ go }: any) {
  const { selected, docs } = useDocs(); const toast = useToast(); const [a, setA] = useState<any>(null); const [prog, setProg] = useState<any>(null);
  const load = () => api.analytics().then(setA).catch((e) => toast(e.message, "err")); useEffect(() => { load(); }, []);
  const doc = docs.find((d: any) => d.id === selected);
  const sweep = async () => { setProg({ done: 0, total: 1 }); try {
    await api.ocr("document", selected!, "tesseract_auto");
    const { job_id } = await api.generate({ document_ids: [selected], mode: "sweep", ocr_engine: "tesseract_auto", seed: 5 }); await api.runJob(job_id, (done, total) => setProg({ done, total })); toast("Evaluation complete"); load(); }
    catch (e: any) { toast(e.message, "err"); } finally { setProg(null); } };
  const tech = a ? scale(a.per_technique, (r) => ({ name: r.name, cer: r.cer * 100, wer: r.wer * 100 })) : [];
  const pre = a ? scale(a.per_preset, (r) => ({ name: r.name, cer: r.cer * 100, wer: r.wer * 100 })) : [];
  const pairs = a ? a.pairs.slice(0, 24).map((p: any) => ({ name: p.label, cer: p.augmented_cer * 100, wer: p.augmented_wer * 100, ocer: p.original_cer == null ? null : p.original_cer * 100 })) : [];
  return (
    <Page title="OCR Robustness Analytics" subtitle="Every number here is aggregated from OCR runs that had reference text (CER = (S+D+I)/reference chars, WER = (S+D+I)/reference words). Nothing is estimated or simulated.">
      <Card title="Run evaluation sweep" subtitle="Applies each of the 18 techniques alone to the selected document, runs Tesseract on every result and on the original (requires reference text on the document).">
        <div className="grid md:grid-cols-3 gap-3 items-end"><DocSelect /><Btn icon={FlaskConical} loading={!!prog} disabled={!selected || !doc?.ground_truth} onClick={sweep}>Run per-technique sweep</Btn>
          <p className="text-xs text-slate-500">{doc && !doc.ground_truth ? "Selected document has no reference text - add it in OCR Testing (sample documents include it automatically)." : "Takes about a minute (18 OCR runs)."}</p></div>{prog && <div className="mt-3"><Progress {...prog} /></div>}</Card>
      {!a || a.evaluated_runs === 0 ? <Card><Empty icon={BarChart3} title="No evaluated OCR runs yet" hint="Generate a sample document, then run the sweep above, or run OCR on variants in OCR Testing." action={<Btn onClick={() => go("ocr")}>Go to OCR Testing</Btn>} /></Card> : (<>
        <p className="text-sm text-slate-600">{a.evaluated_runs} evaluated runs · {a.runs_without_reference} runs without reference text excluded.</p>
        <div className="grid xl:grid-cols-2 gap-4">
          <Card title="Per-augmentation performance" subtitle="Single-technique images only, mean over runs">{tech.length ? <Chart data={tech} /> : <Empty title="Run the sweep to compare techniques" />}</Card>
          <Card title="Per-preset performance">{pre.length ? <Chart data={pre} /> : <Empty title="No preset runs evaluated" hint="Generate preset variants and run OCR on them." />}</Card>
          <Card title="Original vs augmented" className="xl:col-span-2" subtitle="Per generated image; hover for the original page’s CER"><Chart data={pairs} h={320} /></Card></div>
        <Card title="Evaluation table"><div className="overflow-auto"><table className="text-sm w-full"><thead><tr className="text-left text-slate-500 text-xs"><th className="py-1">Technique</th><th>Runs</th><th>CER</th><th>WER</th></tr></thead><tbody>
          {a.per_technique.map((r: any) => <tr key={r.key} className="border-t border-slate-100"><td className="py-1">{r.name}</td><td>{r.n}</td><td>{pct(r.cer)}</td><td>{pct(r.wer)}</td></tr>)}</tbody></table></div></Card></>)}
    </Page>);
}
