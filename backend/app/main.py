"""ScanAugment AI - FastAPI backend.  Run:  uvicorn app.main:app --reload --port 8000"""
import json
import os
import re
import hashlib
import time
import threading
import sqlite3
import uuid
import zipfile  # noqa: F401
from pathlib import Path
from typing import List, Optional

import cv2
from fastapi import FastAPI, File, UploadFile, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import auth

from . import db
from .config import DATA, EXPORTS, REPORTS, UPLOADS, GENERATED, MAX_UPLOAD_MB
from .services import alignment, augment as A, core, dataset, generative, ocr, preprocess, report
from .services.presets import PRESETS

db.init()
app = FastAPI(title="ScanAugment AI", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["*"],
                   allow_headers=["*"], expose_headers=["X-Aug-Info"])


@app.exception_handler(core.NotFoundError)
async def not_found(_, e):
    return JSONResponse({"detail": str(e)}, status_code=404)

@app.exception_handler(core.UserError)
async def user_error(_, e):
    return JSONResponse({"detail": str(e)}, status_code=400)


JOBS: dict = {}

PUBLIC_AUTH_PATHS = {"/api/health", "/api/auth/register", "/api/auth/login", "/api/auth/refresh", "/api/auth/forgot-password", "/api/auth/reset-password"}

@app.middleware("http")
async def require_login(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and path not in PUBLIC_AUTH_PATHS:
        header = request.headers.get("authorization", "")
        token = header[7:] if header.lower().startswith("bearer ") else request.cookies.get("scanaugment_access", "")
        claims = auth.decode_token(token) if token else None
        renewed=None
        # <img> and ordinary download requests cannot attach JS bearer headers. Renew their
        # short-lived access cookie from the HttpOnly refresh cookie without rotating the latter.
        if not claims and not header:
            refresh_claims=auth.decode_token(request.cookies.get("scanaugment_refresh", ""),"refresh")
            if refresh_claims:
                claims={"sub":refresh_claims["sub"]}; renewed=auth.access_token(int(claims["sub"]))
        if not claims:
            return JSONResponse({"detail": "Authentication required."}, status_code=401)
        user = db.q1("SELECT id,full_name,email,username,created_at FROM users WHERE id=?", (claims["sub"],))
        if not user:
            return JSONResponse({"detail": "Authentication required."}, status_code=401)
        request.state.user_id = user["id"]
        context = db.set_current_user(user["id"])
        try:
            response=await call_next(request)
            if renewed: response.set_cookie("scanaugment_access",renewed,httponly=True,samesite="lax",secure=request.url.scheme == "https",max_age=int(os.getenv("SCANAUGMENT_ACCESS_TOKEN_MINUTES","30"))*60)
            return response
        finally:
            db.reset_current_user(context)
    return await call_next(request)

class RegisterReq(BaseModel):
    full_name: str
    email: str
    username: str
    password: str
    confirm_password: str
    terms_accepted: bool

class LoginReq(BaseModel):
    identifier: str
    password: str
    remember_me: bool = False


def _claim_legacy_workspace(uid: int):
    """Assign pre-auth single-user rows to the first account and move their files into its workspace."""
    import shutil
    for table, root in (("documents",UPLOADS),("generated",GENERATED),("exports",EXPORTS),("reports",REPORTS)):
        for row in db.q(f"SELECT id,path FROM {table} WHERE user_id IS NULL"):
            old=Path(row["path"]) if row.get("path") else None
            new=old
            if old and old.is_file():
                target=DATA/"users"/str(uid)/root.name/old.name
                target.parent.mkdir(parents=True,exist_ok=True)
                if target.resolve()!=old.resolve(): shutil.move(str(old),str(target))
                new=target
            db.ex(f"UPDATE {table} SET user_id=?,path=? WHERE id=?",(uid,str(new) if new else None,row["id"]))
    for table in ("batches","ocr_results","history","ground_truth","quality_analysis","datasets","dataset_items","dataset_splits","activity_logs"):
        db.ex(f"UPDATE {table} SET user_id=? WHERE user_id IS NULL",(uid,))
    legacy=db.q("SELECT key,value FROM settings WHERE user_id IS NULL")
    if legacy:
        merged=db.DEFAULT_SETTINGS.copy(); merged.update({r["key"]:json.loads(r["value"]) for r in legacy})
        db.ex("INSERT INTO user_settings(user_id,value) VALUES(?,?)",(uid,json.dumps(merged)))
        db.ex("UPDATE settings SET user_id=? WHERE user_id IS NULL",(uid,))

@app.post("/api/auth/register")
def register(req: RegisterReq, request: Request, response: Response):
    ip = request.client.host if request.client else "unknown"
    if auth.rate_limited("register:" + ip, 5): raise HTTPException(429, "Too many registration attempts. Try again later.")
    name, email, username = req.full_name.strip(), req.email.strip().lower(), req.username.strip()
    if len(name) < 2 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): raise HTTPException(422, "Enter a valid name and email address.")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username): raise HTTPException(422, "Username must be 3â€“32 letters, numbers, dots, underscores, or hyphens.")
    if len(req.password) < 8: raise HTTPException(422, "Password must be at least 8 characters.")
    if req.password != req.confirm_password: raise HTTPException(422, "Passwords do not match.")
    if not req.terms_accepted: raise HTTPException(422, "Accept the terms and privacy notice to create an account.")
    if db.q1("SELECT id FROM users WHERE email=? OR username=?", (email, username)): raise HTTPException(409, "That email or username is already registered.")
    try:
        uid = db.ex("INSERT INTO users(full_name,email,username,password_hash,created_at) VALUES(?,?,?,?,?)", (name,email,username,auth.hash_password(req.password),db.now()))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "That email or username is already registered.")
    user = db.q1("SELECT id,full_name,email,username,created_at FROM users WHERE id=?", (uid,))
    if db.q1("SELECT COUNT(*) AS n FROM users")["n"] == 1:
        _claim_legacy_workspace(uid)
    tokens=auth.issue(uid, remember=True); response.set_cookie("scanaugment_access",tokens["access_token"],httponly=True,samesite="lax",secure=request.url.scheme == "https",max_age=tokens["expires_in"]); response.set_cookie("scanaugment_refresh",tokens["refresh_token"],httponly=True,samesite="lax",secure=request.url.scheme == "https",max_age=tokens["refresh_expires_in"]); return {"user": user, **tokens}

@app.post("/api/auth/login")
def login(req: LoginReq, request: Request, response: Response):
    ip = request.client.host if request.client else "unknown"
    key = "login:" + ip
    if auth.rate_limited(key, 10): raise HTTPException(429, "Too many sign-in attempts. Try again later.")
    ident = req.identifier.strip()
    user = db.q1("SELECT * FROM users WHERE email=? OR username=?", (ident.lower(), ident))
    if not user or not auth.check_password(user["password_hash"], req.password): raise HTTPException(401, "Incorrect email/username or password.")
    tokens=auth.issue(user["id"], remember=req.remember_me); response.set_cookie("scanaugment_access",tokens["access_token"],httponly=True,samesite="lax",secure=request.url.scheme == "https",max_age=tokens["expires_in"]); response.set_cookie("scanaugment_refresh",tokens["refresh_token"],httponly=True,samesite="lax",secure=request.url.scheme == "https",max_age=tokens["refresh_expires_in"]); return {"user": auth.public_user(user), **tokens}

@app.post("/api/auth/refresh")
def refresh(body: dict, request: Request, response: Response):
    claims = auth.decode_token(str(body.get("refresh_token", "")), "refresh")
    if not claims: raise HTTPException(401, "Refresh token is invalid or expired. Please sign in again.")
    db.ex("DELETE FROM refresh_tokens WHERE jti=?", (claims["jti"],))
    tokens=auth.issue(int(claims["sub"]), remember=bool(claims.get("remember"))); response.set_cookie("scanaugment_access",tokens["access_token"],httponly=True,samesite="lax",secure=request.url.scheme == "https",max_age=tokens["expires_in"]); response.set_cookie("scanaugment_refresh",tokens["refresh_token"],httponly=True,samesite="lax",secure=request.url.scheme == "https",max_age=tokens["refresh_expires_in"]); return tokens

@app.post("/api/auth/logout")
def logout(request: Request, response: Response, body: dict = {}):
    token = str(body.get("refresh_token", "")); claims = auth.decode_token(token, "refresh")
    if claims and int(claims["sub"]) == request.state.user_id: db.ex("DELETE FROM refresh_tokens WHERE jti=?", (claims["jti"],))
    response.delete_cookie("scanaugment_access", httponly=True, samesite="lax")
    response.delete_cookie("scanaugment_refresh", httponly=True, samesite="lax")
    return {"ok": True}

@app.delete("/api/auth/account")
def delete_account(request: Request, response: Response):
    uid=request.state.user_id
    core.purge_all()
    for table in ("ground_truth","quality_analysis","dataset_items","dataset_splits","datasets","reports","user_settings","activity_logs","settings","history","ocr_results","generated","batches","documents","exports"):
        db.ex(f"DELETE FROM {table} WHERE user_id=?",(uid,))
    import shutil
    shutil.rmtree(DATA / "users" / str(uid),ignore_errors=True)
    for root in (UPLOADS,GENERATED,EXPORTS,REPORTS): shutil.rmtree(root / "users" / str(uid),ignore_errors=True)
    db.ex("DELETE FROM users WHERE id=?",(uid,))
    response.delete_cookie("scanaugment_access", httponly=True, samesite="lax")
    response.delete_cookie("scanaugment_refresh", httponly=True, samesite="lax")
    return {"ok":True}

@app.get("/api/auth/me")
def me(request: Request):
    return db.q1("SELECT id,full_name,email,username,created_at FROM users WHERE id=?", (request.state.user_id,))

@app.post("/api/auth/forgot-password")
def forgot_password(body: dict, request: Request):
    ip = request.client.host if request.client else "unknown"
    if auth.rate_limited("forgot:" + ip, 5): raise HTTPException(429, "Too many reset requests. Try again later.")
    email = str(body.get("email", "")).strip().lower()
    user = db.q1("SELECT id FROM users WHERE email=?", (email,))
    if user:
        raw = auth.new_reset(user["id"])
        # For local development only: never include the token in the API response.
        try:
            sent=auth.send_reset_email(email,raw)
        except Exception as exc:
            sent=False
            print(f"[ScanAugment] SMTP delivery failed: {type(exc).__name__}")
        if not sent: print(f"[ScanAugment local password reset] user={user['id']} token={raw}")
    return {"message": "If that account exists, password reset instructions have been sent."}

@app.post("/api/auth/reset-password")
def reset_password(body: dict):
    raw = str(body.get("token", "")); password = str(body.get("password", ""))
    if len(password) < 8: raise HTTPException(422, "Password must be at least 8 characters.")
    digest = hashlib.sha256(raw.encode()).hexdigest()
    row = db.q1("SELECT * FROM password_reset_tokens WHERE token_hash=? AND used_at IS NULL AND expires_at>?", (digest,db.now()))
    if not row: raise HTTPException(400, "Reset link is invalid or expired.")
    db.ex("UPDATE users SET password_hash=? WHERE id=?", (auth.hash_password(password),row["user_id"]))
    db.ex("UPDATE password_reset_tokens SET used_at=? WHERE id=?", (db.now(),row["id"]))
    db.ex("DELETE FROM refresh_tokens WHERE user_id=?", (row["user_id"],))
    return {"ok": True}

@app.put("/api/auth/profile")
def update_profile(body: dict, request: Request):
    name, email, username = str(body.get("full_name", "")).strip(), str(body.get("email", "")).strip().lower(), str(body.get("username", "")).strip()
    if not name or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username): raise HTTPException(422, "Enter a valid name, email, and username.")
    try: db.ex("UPDATE users SET full_name=?,email=?,username=? WHERE id=?", (name,email,username,request.state.user_id))
    except sqlite3.IntegrityError: raise HTTPException(409, "That email or username is already in use.")
    return me(request)

@app.put("/api/auth/password")
def change_password(body: dict, request: Request):
    user = db.q1("SELECT * FROM users WHERE id=?", (request.state.user_id,))
    if not auth.check_password(user["password_hash"], str(body.get("current_password", ""))): raise HTTPException(400, "Current password is incorrect.")
    new = str(body.get("new_password", ""))
    if len(new) < 8: raise HTTPException(422, "New password must be at least 8 characters.")
    db.ex("UPDATE users SET password_hash=? WHERE id=?", (auth.hash_password(new),request.state.user_id))
    db.ex("DELETE FROM refresh_tokens WHERE user_id=?", (request.state.user_id,))
    return {"ok": True}



def _job(fn):
    owner = db.current_user()
    jid = uuid.uuid4().hex[:12]
    JOBS[jid] = {"id": jid, "owner": db.current_user(), "status": "running", "done": 0, "total": 1, "result": None, "error": None}

    def prog(done, total):
        JOBS[jid].update(done=done, total=total)

    def run():
        context = db.set_current_user(owner)
        try:
            JOBS[jid]["result"] = fn(prog)
            JOBS[jid]["status"] = "done"
        except core.UserError as e:
            JOBS[jid].update(status="error", error=str(e))
        except Exception as e:  # keep server alive, show message
            JOBS[jid].update(status="error", error=f"{type(e).__name__}: {e}")
        finally:
            db.reset_current_user(context)
    threading.Thread(target=run, daemon=True).start()
    return jid


def _workspace_folder(root: Path):
    uid=db.current_user()
    folder=DATA / "users" / str(uid) / root.name if uid is not None else root
    folder.mkdir(parents=True,exist_ok=True)
    return folder

def _img_response(path, w=None, fmt="jpg", name=None, download=False):
    img = core.load(path)
    if w:
        img = preprocess.resize_max(img, int(w))
    ok, buf = cv2.imencode(".png" if fmt == "png" else ".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    headers = {"Content-Disposition": f'attachment; filename="{name}"'} if download else {}
    return Response(buf.tobytes(), media_type="image/png" if fmt == "png" else "image/jpeg", headers=headers)


# ------------------------------------------------------------------ system ---
@app.get("/api/health")
def health():
    return {"ok": True, "ocr": ocr.status(), "diffusion": generative.diffusion_status(), "max_upload_mb": db.get_settings()["max_upload_mb"]}


@app.get("/api/dashboard")
def dashboard():
    return core.dashboard()


@app.get("/api/settings")
def get_settings():
    return db.get_settings()


@app.put("/api/settings")
def put_settings(body: dict):
    return db.set_settings(body)


@app.delete("/api/data")
def purge():
    core.purge_all()
    return {"ok": True}


# --------------------------------------------------------------- documents ---
@app.post("/api/documents/upload")
async def upload(files: List[UploadFile] = File(...)):
    docs, errors = [], []
    for f in files:
        try:
            data = await f.read()
            docs += core.ingest_file(f.filename, data)
        except core.UserError as e:
            errors.append({"file": f.filename, "error": str(e)})
    if docs:
        db.log("upload", f"{len(docs)} page(s) from {len(files)} file(s)")
    return {"documents": docs, "errors": errors}


class SampleReq(BaseModel):
    kind: str = "lease"


@app.post("/api/documents/sample")
def sample(req: SampleReq):
    d = core.add_sample(req.kind)
    db.log("sample", d["filename"])
    return d


@app.get("/api/documents")
def documents():
    return db.q("""SELECT d.*, (SELECT COUNT(*) FROM generated g WHERE g.document_id=d.id) AS generated_count FROM documents d ORDER BY d.id DESC""")


@app.get("/api/documents/{did}")
def document(did: int):
    return core._doc(did)


@app.delete("/api/documents/{did}")
def del_document(did: int):
    core._doc(did)
    core.delete_document(did)
    return {"ok": True}


class GTReq(BaseModel):
    text: str
    verified: bool = False


@app.get("/api/documents/{did}/ground_truth")
def get_gt(did: int):
    d = core._doc(did)
    return {"document_id": did, "text": d.get("ground_truth") or "", "verified": bool(d.get("ground_truth_verified"))}

@app.put("/api/documents/{did}/ground_truth")
def set_gt(did: int, req: GTReq):
    core._doc(did)
    text = req.text.strip() or None
    db.ex("UPDATE documents SET ground_truth=?,ground_truth_verified=? WHERE id=?", (text,int(bool(text and req.verified)),did))
    if text:
        db.ex("INSERT INTO ground_truth(document_id,text,verified,updated_at) VALUES(?,?,?,?) ON CONFLICT(document_id,user_id) DO UPDATE SET text=excluded.text,verified=excluded.verified,updated_at=excluded.updated_at", (did,text,int(req.verified),db.now()))
    else:
        db.ex("DELETE FROM ground_truth WHERE document_id=?", (did,))
    return core._doc(did)

@app.get("/api/ground-truth")
def ground_truth_list():
    return db.q("SELECT id,filename,page,ground_truth,ground_truth_verified,created_at FROM documents ORDER BY id DESC")


@app.get("/api/documents/{did}/image")
def doc_image(did: int, w: Optional[int] = None, processed: bool = False):
    d = core._doc(did)
    if processed:
        img, _ = preprocess.preprocess(core.load(d["path"]))
        if w:
            img = preprocess.resize_max(img, w)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        return Response(buf.tobytes(), media_type="image/jpeg")
    return _img_response(d["path"], w)


@app.get("/api/documents/{did}/analyze")
def analyze(did: int):
    result=core.analyze(did)
    db.ex("INSERT INTO quality_analysis(document_id,result,created_at) VALUES(?,?,?)",(did,json.dumps(result),db.now()))
    return result


# ------------------------------------------------------------ augmentation ---
@app.get("/api/augment/catalog")
def catalog():
    return {"techniques": A.catalog(), "presets": [{"id": k, **v} for k, v in PRESETS.items()],
            "paper_styles": list(generative.PAPER_STYLES), "diffusion": generative.diffusion_status()}


class PreviewReq(BaseModel):
    document_id: int
    params: dict = {}
    preset: Optional[str] = None
    seed: int = 1
    paper_style: Optional[str] = None
    backend: str = "procedural"


@app.post("/api/augment/preview")
def preview(req: PreviewReq):
    out, info = core.preview_image(req.document_id, req.params, req.preset, req.seed, req.paper_style, req.backend)
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return Response(buf.tobytes(), media_type="image/jpeg", headers={"X-Aug-Info": json.dumps(info)})


class GenReq(BaseModel):
    document_ids: List[int]
    mode: str = "custom"           # custom | preset | random | combined | single | sweep
    preset: Optional[str] = None
    params: dict = {}
    count: int = 4
    jitter: float = 0.25
    seed: Optional[int] = None
    paper_style: Optional[str] = None
    backend: str = "procedural"
    ocr_engine: Optional[str] = None   # if set, run OCR on every generated image


@app.post("/api/augment/generate")
def generate(req: GenReq):
    for i in req.document_ids:
        core._doc(i)

    def work(prog):
        made, total_steps, step = [], 0, 0
        per = (18 if req.mode == "sweep" else req.count)
        total_steps = len(req.document_ids) * per * (2 if req.ocr_engine else 1)

        def bump(*_):
            nonlocal step
            step += 1
            prog(step, total_steps)
        for did in req.document_ids:
            if req.mode == "sweep":
                rows, bid = core.generate_single_technique_sweep(did, seed=req.seed or 1, progress=bump)
            else:
                rows, bid = core.generate(did, req.mode, req.preset, req.params, req.count, req.jitter, req.seed, req.paper_style, req.backend, progress=bump)
            if req.ocr_engine:
                for r in rows:
                    core.run_ocr("generated", r["id"], req.ocr_engine)
                    bump()
            made += [r["id"] for r in rows]
        return {"generated_ids": made}
    return {"job_id": _job(work)}


@app.get("/api/jobs/{jid}")
def job(jid: str):
    j = JOBS.get(jid)
    if not j or j.get("owner") not in (None, db.current_user()):
        raise core.NotFoundError("Unknown job.")
    return j


# --------------------------------------------------------------- generated ---
@app.get("/api/generated")
def generated(document_id: Optional[int] = None):
    sql = """SELECT g.*, d.filename, d.page FROM generated g JOIN documents d ON d.id=g.document_id"""
    rows = db.q(sql + (" WHERE g.document_id=? ORDER BY g.id DESC" if document_id else " ORDER BY g.id DESC"), (document_id,) if document_id else ())
    for r in rows:
        r["params"] = json.loads(r["params"]); r["techniques"] = json.loads(r["techniques"])
        o = db.q1("SELECT cer,wer FROM ocr_results WHERE kind='generated' AND ref_id=? AND cer IS NOT NULL ORDER BY id DESC", (r["id"],))
        r["cer"], r["wer"] = (o["cer"], o["wer"]) if o else (None, None)
    return rows


@app.get("/api/generated/{gid}/image")
def gen_image(gid: int, w: Optional[int] = None, download: bool = False):
    g = db.q1("SELECT * FROM generated WHERE id=?", (gid,))
    if not g:
        raise core.NotFoundError("Image not found.")
    return _img_response(g["path"], w, "png" if download else "jpg", f"scanaugment_{gid}.png", download)


@app.delete("/api/generated/{gid}")
def del_generated(gid: int):
    if not db.q1("SELECT id FROM generated WHERE id=?",(gid,)): raise core.NotFoundError("Generated image not found.")
    core.delete_generated(gid)
    return {"ok": True}


# --------------------------------------------------------------------- OCR ---
@app.get("/api/ocr/status")
def ocr_status():
    return ocr.status()


class OcrReq(BaseModel):
    kind: str
    id: int
    engine: str = "tesseract_smart"


@app.post("/api/ocr/run")
def ocr_run(req: OcrReq):
    return core.run_ocr(req.kind, req.id, req.engine)


@app.get("/api/ocr/results")
def ocr_results(kind: str, ref_id: int):
    if kind=="document": core._doc(ref_id)
    elif kind=="generated":
        g=db.q1("SELECT id,document_id FROM generated WHERE id=?",(ref_id,))
        if not g: raise core.NotFoundError("Generated image not found.")
        core._doc(g["document_id"])
    else: raise core.UserError("kind must be document or generated")
    return db.q("SELECT * FROM ocr_results WHERE kind=? AND ref_id=? ORDER BY id DESC", (kind, ref_id))

class AlignmentReq(BaseModel):
    reference: str
    prediction: str

@app.post("/api/ocr/alignment")
def ocr_alignment(req: AlignmentReq):
    return {
        "characters": alignment.align(req.reference, req.prediction, "char"),
        "words": alignment.align(req.reference, req.prediction, "word"),
    }

class OcrCorrection(BaseModel):
    text: str

@app.put("/api/ocr/results/{oid}")
def correct_ocr(oid: int, req: OcrCorrection):
    row=db.q1("SELECT * FROM ocr_results WHERE id=?",(oid,))
    if not row: raise core.NotFoundError("OCR result not found.")
    d=core._doc(row["document_id"])
    ref=d.get("ground_truth") if d.get("ground_truth_verified") else None
    ev=__import__("app.services.metrics",fromlist=["evaluate"]).evaluate(ref,req.text)
    db.ex("UPDATE ocr_results SET text=?,cer=?,wer=?,details=? WHERE id=?",(req.text,ev["cer"] if ev else None,ev["wer"] if ev else None,json.dumps({**(ev or {}),"corrected":True}),oid))
    return db.q1("SELECT * FROM ocr_results WHERE id=?",(oid,))

@app.post("/api/ocr/compare")
def ocr_compare(body: dict):
    kind=str(body.get("kind","document")); ref_id=int(body.get("id",0))
    if kind=="document": doc=core._doc(ref_id)
    elif kind=="generated":
        g=db.q1("SELECT * FROM generated WHERE id=?",(ref_id,))
        if not g: raise core.NotFoundError("Generated image not found.")
        doc=core._doc(g["document_id"])
    else: raise core.UserError("kind must be document or generated")
    results=[]
    for spec in ocr.status()["engines"]:
        row={"engine":spec["id"],"name":spec["label"],"available":spec["available"]}
        if not spec["available"]: row["status"]="not installed"; results.append(row); continue
        start=time.perf_counter()
        try:
            saved=core.run_ocr(kind,ref_id,spec["id"])
            row.update({"status":"ok","text":saved["text"],"confidence":saved["confidence"],"cer":saved["cer"],"wer":saved["wer"],"elapsed_ms":round((time.perf_counter()-start)*1000,1),"result_id":saved["id"]})
        except Exception as exc:
            row.update({"status":"error","error":str(exc),"elapsed_ms":round((time.perf_counter()-start)*1000,1)})
        results.append(row)
    return {"reference_verified":bool(doc.get("ground_truth_verified")),"results":results}


@app.get("/api/analytics")
def analytics():
    return core.analytics()


# ----------------------------------------------------------------- exports ---
class DatasetReq(BaseModel):
    generated_ids: Optional[List[int]] = None
    document_ids: Optional[List[int]] = None
    train: float = 70
    validation: float = 15
    test: float = 15


@app.post("/api/dataset/build")
def dataset_build(req: DatasetReq):
    rows = db.q("SELECT * FROM generated ORDER BY id")
    if req.generated_ids:
        s = set(req.generated_ids)
        if len([r for r in rows if r["id"] in s]) != len(s): raise core.NotFoundError("One or more generated images were not found.")
        rows = [r for r in rows if r["id"] in s]
    if req.document_ids:
        s = set(req.document_ids)
        if len([d for d in db.q("SELECT id FROM documents") if d["id"] in s]) != len(s): raise core.NotFoundError("One or more documents were not found.")
        rows = [r for r in rows if r["document_id"] in s]
    docs = {d["id"]: d for d in db.q("SELECT * FROM documents")}
    eligible = [r for r in rows if docs.get(r["document_id"],{}).get("ground_truth") and docs[r["document_id"]].get("ground_truth_verified")]
    skipped = len(rows) - len(eligible)
    if not eligible:
        raise core.UserError(f"No generated images have verified ground truth. {skipped} item(s) skipped.")
    ocr_by = {o["ref_id"]: o for o in db.q("SELECT * FROM ocr_results WHERE kind='generated'")}
    fn = f"scanaugment_dataset_{uuid.uuid4().hex[:6]}.zip"
    export_path=_workspace_folder(EXPORTS)/fn
    try: n = dataset.build_zip(export_path, eligible, docs, ocr_by, req.train, req.validation, req.test)
    except ValueError as e: raise core.UserError(str(e))
    meta={"images":n,"skipped_unverified":skipped,"splits":{"train":req.train,"validation":req.validation,"test":req.test}}
    db.ex("INSERT INTO datasets(filename,path,meta,created_at) VALUES(?,?,?,?)",(fn,str(export_path),json.dumps(meta),db.now()))
    ds=db.q1("SELECT id FROM datasets WHERE filename=? ORDER BY id DESC",(fn,)); did=ds["id"]
    mapping=dataset.split_documents([r["document_id"] for r in eligible],req.train,req.validation,req.test)
    for doc_id,split in mapping.items(): db.ex("INSERT INTO dataset_splits(dataset_id,document_id,split) VALUES(?,?,?)",(did,doc_id,split))
    for r in eligible: db.ex("INSERT INTO dataset_items(dataset_id,document_id,generated_id,split) VALUES(?,?,?,?)",(did,r["document_id"],r["id"],mapping[r["document_id"]]))
    eid = db.ex("INSERT INTO exports(kind,filename,path,meta,created_at) VALUES(?,?,?,?,?)", ("dataset", fn, str(export_path), json.dumps({**meta,"dataset_id":did}), db.now()))
    db.log("dataset", f"exported {n} images")
    return db.q1("SELECT * FROM exports WHERE id=?", (eid,))


@app.get("/api/dataset/validate")
def dataset_validate():
    rows = db.q("SELECT * FROM generated ORDER BY id")
    docs = {d["id"]:d for d in db.q("SELECT * FROM documents")}
    eligible = [r for r in rows if docs.get(r["document_id"],{}).get("ground_truth") and docs[r["document_id"]].get("ground_truth_verified")]
    splits = dataset.split_documents([r["document_id"] for r in eligible])
    result = dataset.validate(eligible,docs,splits)
    result["skipped_unverified"] = len(rows)-len(eligible)
    result["eligible_items"] = len(eligible)
    return result

@app.get("/api/dataset/stats")
def dataset_stats():
    g = db.q("SELECT techniques, preset, mode, document_id FROM generated")
    tech, modes = {}, {}
    for r in g:
        for t in json.loads(r["techniques"] or "[]"):
            tech[t] = tech.get(t, 0) + 1
        modes[r["mode"]] = modes.get(r["mode"], 0) + 1
    return {"images": len(g), "source_documents": len({r["document_id"] for r in g}),
            "with_ground_truth": db.q1("SELECT COUNT(*) n FROM documents WHERE ground_truth IS NOT NULL AND id IN (SELECT document_id FROM generated)")["n"],
            "technique_counts": [{"name": k, "count": v} for k, v in sorted(tech.items(), key=lambda x: -x[1])],
            "mode_counts": [{"name": k, "count": v} for k, v in modes.items()]}


class ReportReq(BaseModel):
    document_id: int
    generated_ids: Optional[List[int]] = None
    title: Optional[str] = None


@app.post("/api/reports/generate")
def make_report(req: ReportReq):
    doc = core._doc(req.document_id)
    rows = db.q("SELECT * FROM generated WHERE document_id=? ORDER BY id", (req.document_id,))
    if req.generated_ids:
        s = set(req.generated_ids)
        matched=[r for r in rows if r["id"] in s]
        if len(matched) != len(s): raise core.NotFoundError("One or more generated images were not found.")
        rows=matched
    if not rows:
        raise core.UserError("This document has no generated images yet.")
    rows = rows[:24]
    og = lambda k, i: db.q1("SELECT * FROM ocr_results WHERE kind=? AND ref_id=? ORDER BY (cer IS NULL), id DESC", (k, i))
    fn = f"scanaugment_report_{uuid.uuid4().hex[:6]}.pdf"
    report_path=_workspace_folder(REPORTS)/fn
    report.build_report(report_path, req.title or f"{doc['filename']} - page {doc['page']}", doc, og("document", doc["id"]),
                        [{"row": r, "ocr": og("generated", r["id"])} for r in rows])
    eid = db.ex("INSERT INTO exports(kind,filename,path,meta,created_at) VALUES(?,?,?,?,?)", ("report", fn, str(report_path), json.dumps({"variants": len(rows)}), db.now()))
    db.log("report", f"report for document {doc['id']}")
    return db.q1("SELECT * FROM exports WHERE id=?", (eid,))


@app.get("/api/exports")
def exports(kind: Optional[str] = None):
    return db.q("SELECT * FROM exports" + (" WHERE kind=?" if kind else "") + " ORDER BY id DESC", (kind,) if kind else ())


@app.get("/api/exports/{eid}/download")
def export_download(eid: int):
    e = db.q1("SELECT * FROM exports WHERE id=?", (eid,))
    if not e or not Path(e["path"]).exists():
        raise core.NotFoundError("Export not found.")
    return FileResponse(e["path"], filename=e["filename"], media_type="application/pdf" if e["kind"] == "report" else "application/zip")


@app.delete("/api/exports/{eid}")
def export_delete(eid: int):
    e = db.q1("SELECT * FROM exports WHERE id=?", (eid,))
    if not e: raise core.NotFoundError("Export not found.")
    if e:
        core._rm(e["path"]); db.ex("DELETE FROM exports WHERE id=?", (eid,))
    return {"ok": True}


# Serve the built frontend (npm run build) if present
_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="ui")

