// Same-origin API client. Access credentials are held only in browser storage and sent as bearer headers;
// the backend also sets a short-lived HttpOnly cookie for protected <img> and download requests.
const ACCESS = "scanaugment.access"; const REFRESH = "scanaugment.refresh";
export const token = () => localStorage.getItem(ACCESS) || sessionStorage.getItem(ACCESS) || "";
const refreshToken = () => localStorage.getItem(REFRESH) || sessionStorage.getItem(REFRESH) || "";
export function clearAuth() { localStorage.removeItem(ACCESS); localStorage.removeItem(REFRESH); sessionStorage.removeItem(ACCESS); sessionStorage.removeItem(REFRESH); window.dispatchEvent(new Event("scanaugment:logout")); }
async function req(path: string, opts: RequestInit = {}, retried = false): Promise<any> {
  const headers = new Headers(opts.headers || {}); const access = token();
  if (access) headers.set("Authorization", `Bearer ${access}`);
  const r = await fetch("/api" + path, { ...opts, headers, credentials: "same-origin" });
  if (r.status === 401 && !retried && !path.startsWith("/auth/")) {
    const refresh = refreshToken();
    if (refresh) { try { const rr=await fetch("/api/auth/refresh",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({refresh_token:refresh}),credentials:"same-origin"}); if(rr.ok){saveTokens(await rr.json());return req(path,opts,true);} } catch {} }
    clearAuth();
  }
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch {} throw new Error(typeof m === "string" ? m : JSON.stringify(m)); }
  return r.json();
}
function saveTokens(data: any) { const store=data.remembered?localStorage:sessionStorage; const other=data.remembered?sessionStorage:localStorage; other.removeItem(ACCESS);other.removeItem(REFRESH);if(data.access_token)store.setItem(ACCESS,data.access_token);if(data.refresh_token)store.setItem(REFRESH,data.refresh_token);return data; }
const J = (method: string, body?: any) => ({ method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
export const api = {
  health: () => req("/health"),
  register: async (b: any) => saveTokens(await req("/auth/register", J("POST", b))),
  login: async (b: any) => saveTokens(await req("/auth/login", J("POST", b))),
  me: () => req("/auth/me"),
  logout: async () => { try { await req("/auth/logout", J("POST", { refresh_token: refreshToken() })); } finally { clearAuth(); } },
  forgot: (email: string) => req("/auth/forgot-password", J("POST", { email })),
  resetPassword: (token: string, password: string) => req("/auth/reset-password", J("POST", { token, password })),
  updateProfile: (b: any) => req("/auth/profile", J("PUT", b)),
  changePassword: (b: any) => req("/auth/password", J("PUT", b)),
  deleteAccount: async () => { await req("/auth/account", { method: "DELETE" }); clearAuth(); },
  dashboard: () => req("/dashboard"), catalog: () => req("/augment/catalog"),
  docs: () => req("/documents"), doc: (id: number) => req(`/documents/${id}`), delDoc: (id: number) => req(`/documents/${id}`, J("DELETE")),
  upload: (files: File[]) => { const f = new FormData(); files.forEach((x) => f.append("files", x)); return req("/documents/upload", { method: "POST", body: f }); },
  sample: (kind: string) => req("/documents/sample", J("POST", { kind })), setGT: (id: number, text: string, verified = false) => req(`/documents/${id}/ground_truth`, J("PUT", { text, verified })),
  analyze: (id: number) => req(`/documents/${id}/analyze`),
  generate: (b: any) => req("/augment/generate", J("POST", b)), job: (id: string) => req(`/jobs/${id}`),
  generated: (docId?: number) => req("/generated" + (docId ? `?document_id=${docId}` : "")), delGen: (id: number) => req(`/generated/${id}`, J("DELETE")),
  ocr: (kind: string, id: number, engine: string) => req("/ocr/run", J("POST", { kind, id, engine })), ocrResults: (kind: string, id: number) => req(`/ocr/results?kind=${kind}&ref_id=${id}`), align: (reference: string, prediction: string) => req("/ocr/alignment", J("POST", { reference, prediction })), compareOcr: (kind: string,id: number) => req("/ocr/compare",J("POST",{kind,id})), correctOcr: (id:number,text:string) => req(`/ocr/results/${id}`,J("PUT",{text})),
  analytics: () => req("/analytics"), datasetStats: () => req("/dataset/stats"), datasetValidate: () => req("/dataset/validate"), buildDataset: (b: any) => req("/dataset/build", J("POST", b)),
  report: (b: any) => req("/reports/generate", J("POST", b)), exports: (kind?: string) => req("/exports" + (kind ? `?kind=${kind}` : "")), delExport: (id: number) => req(`/exports/${id}`, J("DELETE")),
  settings: () => req("/settings"), saveSettings: (s: any) => req("/settings", J("PUT", s)), purge: () => req("/data", J("DELETE")),
  docImg: (id: number, w?: number, processed = false) => `/api/documents/${id}/image?${w ? "w=" + w + "&" : ""}${processed ? "processed=true&" : ""}t=1`,
  genImg: (id: number, w?: number) => `/api/generated/${id}/image${w ? "?w=" + w : ""}`, genDownload: (id: number) => `/api/generated/${id}/image?download=true`,
  exportUrl: (id: number) => `/api/exports/${id}/download`,
  async preview(body: any): Promise<{ url: string; info: any }> {
    const r = await fetch("/api/augment/preview", J("POST", body));
    if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail; } catch {} throw new Error(m); }
    return { url: URL.createObjectURL(await r.blob()), info: JSON.parse(r.headers.get("X-Aug-Info") || "{}") };
  },
  async runJob(jobId: string, onProgress?: (d: number, t: number) => void): Promise<any> {
    for (;;) { const j = await req(`/jobs/${jobId}`); onProgress?.(j.done, j.total);
      if (j.status === "done") return j.result; if (j.status === "error") throw new Error(j.error); await new Promise((r) => setTimeout(r, 500)); }
  },
};
export const pct = (v: number | null | undefined) => (v == null ? "n/a" : (v * 100).toFixed(2) + "%");
