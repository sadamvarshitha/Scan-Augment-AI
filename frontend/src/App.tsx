import React, { useEffect, useState } from "react";
import { LayoutDashboard, Upload, SlidersHorizontal, Sparkles, Images, ScanText, BarChart3, PackageOpen, Settings as Cog, Menu, X, ScanLine, ClipboardCheck, UserRound, GitCompareArrows, TextSearch, Activity } from "lucide-react";
import { ToastProvider, DocProvider } from "./components/ui";
import { api, token } from "./api";
import Dashboard from "./pages/Dashboard"; import UploadPage from "./pages/UploadPage"; import Studio from "./pages/Studio"; import Generative from "./pages/Generative";
import Gallery from "./pages/Gallery"; import OcrPage from "./pages/OcrPage"; import Analytics from "./pages/Analytics"; import DatasetPage from "./pages/DatasetPage";
import Reports from "./pages/Reports"; import SettingsPage from "./pages/SettingsPage";
import AuthFlow from "./pages/Auth"; import GroundTruth from "./pages/GroundTruth"; import DatasetValidation from "./pages/DatasetValidation"; import Profile from "./pages/Profile"; import TrainingInfo from "./pages/TrainingInfo"; import QualityAnalyzer from "./pages/QualityAnalyzer"; import OcrComparison from "./pages/OcrComparison"; import ErrorHighlighting from "./pages/ErrorHighlighting";

const NAV = [
  ["dashboard", "Dashboard", LayoutDashboard], ["upload", "Upload & Library", Upload], ["quality", "Quality Analyzer", Activity], ["studio", "Augmentation Studio", SlidersHorizontal],
  ["generative", "AI Image Generation", Sparkles], ["gallery", "Generated Images", Images], ["ocr", "OCR Testing", ScanText], ["comparison", "OCR Comparison", GitCompareArrows], ["errors", "Error Highlighting", TextSearch],
  ["analytics", "Analytics", BarChart3], ["groundtruth", "Ground Truth", ClipboardCheck], ["dataset", "Dataset Generator", PackageOpen], ["profile", "Profile", UserRound], ["settings", "Settings", Cog],
] as const;

function Workspace({user,onUser,onLogout}: any) {
  const [page, setPage] = useState("dashboard"); const [open, setOpen] = useState(false);
  const go = (p: string) => { setPage(p); setOpen(false); };
  const Cur: any = { dashboard: Dashboard, upload: UploadPage, quality: QualityAnalyzer, studio: Studio, generative: Generative, gallery: Gallery, ocr: OcrPage, comparison: OcrComparison, errors: ErrorHighlighting, analytics: Analytics, groundtruth: GroundTruth, dataset: DatasetPage, validation: DatasetValidation, training: TrainingInfo, reports: Reports, profile: (props:any) => <Profile {...props} user={user} onUser={onUser} onLogout={onLogout}/>, settings: SettingsPage }[page];
  return (
    <ToastProvider><DocProvider loader={api.docs}>
      <div className="min-h-screen md:flex">
        <button className="md:hidden fixed top-3 left-3 z-40 bg-navy-900 text-white p-2 rounded-lg" onClick={() => setOpen(!open)} aria-label="Menu">{open ? <X size={18} /> : <Menu size={18} />}</button>
        <aside className={`fixed md:sticky top-0 z-30 h-screen w-64 shrink-0 bg-navy-900 text-slate-200 flex flex-col transition-transform ${open ? "translate-x-0" : "-translate-x-full md:translate-x-0"}`}>
          <div className="px-5 py-5 flex items-center gap-3 border-b border-white/10"><div className="p-2 rounded-xl bg-brand-500 text-white"><ScanLine size={20} /></div>
            <div><p className="font-semibold text-white leading-tight">ScanAugment AI</p><p className="text-[11px] text-slate-400">Scanned Document Augmentation</p></div></div>
          <nav className="flex-1 overflow-y-auto p-3 space-y-1">{NAV.map(([id, label, Icon]) => (
            <button key={id} onClick={() => go(id)} className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition ${page === id ? "bg-white/10 text-white font-medium" : "hover:bg-white/5 text-slate-300"}`}>
              <Icon size={18} className={page === id ? "text-blue-300" : ""} />{label}</button>))}</nav>
          <p className="p-4 text-[11px] text-slate-400 border-t border-white/10">Legal document intelligence · OCR robustness through realistic degradation. Data stays on this machine.</p>
        </aside>
        <main className="flex-1 min-w-0 pt-12 md:pt-0"><Cur go={go} /></main>
      </div></DocProvider></ToastProvider>);
}


export default function App() {
  const [user,setUser]=useState<any>(null); const [loading,setLoading]=useState(true);
  useEffect(()=>{
    let live=true;
    const loggedOut=()=>{if(live){setUser(null);setLoading(false)}};
    window.addEventListener("scanaugment:logout",loggedOut);
    if(token()) api.me().then((u:any)=>{if(live)setUser(u)}).catch(()=>{}).finally(()=>{if(live)setLoading(false)});
    else setLoading(false);
    return ()=>{live=false;window.removeEventListener("scanaugment:logout",loggedOut)};
  },[]);
  if(loading)return <div className="min-h-screen grid place-items-center text-slate-500">Loading your workspace…</div>;
  return user ? <Workspace user={user} onUser={setUser} onLogout={()=>setUser(null)}/> : <AuthFlow onLogin={setUser}/>;
}
