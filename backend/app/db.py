import contextvars, json, re, sqlite3, threading
from contextlib import contextmanager
from datetime import datetime, timezone
from .config import DB_PATH

_lock = threading.RLock()
_user_id = contextvars.ContextVar("scanaugment_user_id", default=None)
USER_TABLES = {"documents", "batches", "generated", "ocr_results", "exports", "settings", "history", "ground_truth", "quality_analysis", "datasets", "dataset_items", "dataset_splits", "reports", "user_settings", "activity_logs"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,full_name TEXT NOT NULL,email TEXT NOT NULL COLLATE NOCASE UNIQUE,username TEXT NOT NULL COLLATE NOCASE UNIQUE,password_hash TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS refresh_tokens(id INTEGER PRIMARY KEY,jti TEXT UNIQUE NOT NULL,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,expires_at TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_refresh_user ON refresh_tokens(user_id);
CREATE TABLE IF NOT EXISTS password_reset_tokens(id INTEGER PRIMARY KEY,token_hash TEXT UNIQUE NOT NULL,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,expires_at TEXT NOT NULL,created_at TEXT NOT NULL,used_at TEXT);
CREATE INDEX IF NOT EXISTS ix_reset_user ON password_reset_tokens(user_id);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, upload_group TEXT, filename TEXT, page INTEGER, path TEXT,width INTEGER,height INTEGER,size_bytes INTEGER,fmt TEXT,ground_truth TEXT,source TEXT,created_at TEXT,user_id INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS batches(id INTEGER PRIMARY KEY, document_id INTEGER, mode TEXT, preset TEXT, count INTEGER, created_at TEXT,user_id INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS generated(id INTEGER PRIMARY KEY, document_id INTEGER, batch_id INTEGER, path TEXT, params TEXT,techniques TEXT, seed INTEGER, mode TEXT, preset TEXT, label TEXT, created_at TEXT,user_id INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS ocr_results(id INTEGER PRIMARY KEY, kind TEXT, ref_id INTEGER, document_id INTEGER, engine TEXT,text TEXT, confidence REAL, cer REAL, wer REAL, details TEXT, created_at TEXT,user_id INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS exports(id INTEGER PRIMARY KEY, kind TEXT, filename TEXT, path TEXT, meta TEXT, created_at TEXT,user_id INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS settings(key TEXT, value TEXT,user_id INTEGER REFERENCES users(id),PRIMARY KEY(user_id,key));
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, event TEXT, detail TEXT, created_at TEXT,user_id INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS ground_truth(id INTEGER PRIMARY KEY,document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,text TEXT NOT NULL,verified INTEGER NOT NULL DEFAULT 0,updated_at TEXT NOT NULL,UNIQUE(document_id,user_id));
CREATE TABLE IF NOT EXISTS quality_analysis(id INTEGER PRIMARY KEY,document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,result TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS datasets(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,filename TEXT,path TEXT,meta TEXT,created_at TEXT);
CREATE TABLE IF NOT EXISTS dataset_items(id INTEGER PRIMARY KEY,dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,generated_id INTEGER REFERENCES generated(id) ON DELETE SET NULL,split TEXT);
CREATE TABLE IF NOT EXISTS dataset_splits(id INTEGER PRIMARY KEY,dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,split TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,filename TEXT,path TEXT,meta TEXT,created_at TEXT);
CREATE TABLE IF NOT EXISTS user_settings(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,value TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS activity_logs(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,event TEXT,detail TEXT,created_at TEXT);
"""

def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def set_current_user(user_id): return _user_id.set(user_id)
def reset_current_user(token): _user_id.reset(token)
def current_user(): return _user_id.get()
@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False); c.row_factory = sqlite3.Row; c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c; c.commit()
    except Exception:
        c.rollback(); raise
    finally:
        c.close()

def init():
    with _lock, conn() as c:
        c.executescript(SCHEMA)
        # Upgrade the original single-user schema in place.
        for table in USER_TABLES:
            cols = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
            if "user_id" not in cols: c.execute(f"ALTER TABLE {table} ADD COLUMN user_id INTEGER REFERENCES users(id)")
        doccols = {r["name"] for r in c.execute("PRAGMA table_info(documents)")}
        if "ground_truth_verified" not in doccols: c.execute("ALTER TABLE documents ADD COLUMN ground_truth_verified INTEGER NOT NULL DEFAULT 0")
        c.execute("UPDATE documents SET ground_truth_verified=1 WHERE source='sample' AND ground_truth IS NOT NULL AND ground_truth_verified=0")
        c.execute("CREATE INDEX IF NOT EXISTS ix_docs_user_id ON documents(user_id,id)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_gen_user_id ON generated(user_id,document_id,id)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_ocr_user_id ON ocr_results(user_id,document_id,id)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_exports_user_id ON exports(user_id,id)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_history_user_id ON history(user_id,id)")
        for table in USER_TABLES:
            c.execute(f"CREATE INDEX IF NOT EXISTS ix_{table}_user_id ON {table}(user_id)")

def _scoped(sql, args):
    uid = current_user()
    if uid is None: return sql, tuple(args)
    # Authentication/session tables are intentionally not scoped by an active workspace.
    tables = {"users", "refresh_tokens", "password_reset_tokens"}
    found = []
    for m in re.finditer(r"\b(?:FROM|JOIN)\s+([A-Za-z_][\w]*)(?:\s+(?:AS\s+)?([A-Za-z_][\w]*))?", sql, re.I):
        # Only filter tables in this SELECT block. Nested SELECTs enforce their own owner checks
        # when queried through db.q, while parent rows are already constrained here.
        depth=0; quoted=False
        for ch in sql[:m.start()]:
            if ch == "'": quoted=not quoted
            elif not quoted and ch == "(": depth+=1
            elif not quoted and ch == ")": depth=max(0,depth-1)
        if depth != 0: continue
        table, alias = m.group(1).lower(), m.group(2)
        if table in USER_TABLES:
            if alias and alias.lower() in {"where", "join", "left", "right", "inner", "outer", "on", "order", "group", "limit"}: alias = table
            found.append((table, alias or table))
    found = list(dict.fromkeys(found))
    if not found: return sql, tuple(args)
    clause = " AND ".join(f"{alias}.user_id=?" for _, alias in found)
    # Place predicates before grouping/order/limits so result filters apply to every joined owner.
    cut = len(sql)
    m = re.search(r"\s+(GROUP\s+BY|ORDER\s+BY|LIMIT|RETURNING)\b", sql, re.I)
    if m: cut = m.start()
    head, tail = sql[:cut], sql[cut:]
    depth=0; where_at=None; i=0
    while i < len(head):
        ch=head[i]
        if ch == "(": depth += 1
        elif ch == ")": depth=max(0,depth-1)
        elif depth == 0 and head[i:i+5].upper() == "WHERE" and (i == 0 or not (head[i-1].isalnum() or head[i-1] == "_")) and (i+5 == len(head) or not (head[i+5].isalnum() or head[i+5] == "_")):
            where_at=i; break
        i += 1
    if where_at is not None: head += " AND " + clause
    else: head += " WHERE " + clause
    return head + tail, tuple(args) + (uid,) * len(found)

def _write_scope(sql, args):
    uid = current_user()
    if uid is None: return sql, tuple(args)
    m = re.match(r"\s*INSERT\s+INTO\s+(\w+)\s*\(([^)]*)\)\s*VALUES\s*\(([^)]*)\)", sql, re.I)
    if m and m.group(1).lower() in USER_TABLES and "user_id" not in m.group(2).lower():
        sql = sql[:m.end()] + sql[m.end():]
        sql = sql.replace(m.group(2), m.group(2) + ",user_id", 1).replace(m.group(3), m.group(3) + ",?", 1)
        return sql, tuple(args) + (uid,)
    m = re.match(r"\s*(UPDATE|DELETE\s+FROM)\s+(\w+)", sql, re.I)
    if m and m.group(2).lower() in USER_TABLES:
        # These statements do not have FROM/JOIN aliases, so scope their target explicitly.
        cut = len(sql); tail = ""
        order = re.search(r"\s+(ORDER\s+BY|LIMIT|RETURNING)\b", sql, re.I)
        if order: cut=order.start(); tail=sql[cut:]
        head=sql[:cut]
        if re.search(r"\bWHERE\b", head, re.I): head += " AND user_id=?"
        else: head += " WHERE user_id=?"
        return head+tail, tuple(args)+(uid,)
    return sql, tuple(args)

def q(sql, args=()):
    sql, args = _scoped(sql, args)
    with _lock, conn() as c: return [dict(r) for r in c.execute(sql, args).fetchall()]
def q1(sql, args=()):
    rows = q(sql, args); return rows[0] if rows else None
def ex(sql, args=()):
    sql, args = _write_scope(sql, args)
    with _lock, conn() as c: return c.execute(sql, args).lastrowid
def log(event, detail=""):
    stamp=now(); ex("INSERT INTO history(event,detail,created_at) VALUES(?,?,?)",(event,detail,stamp))
    if current_user() is not None: ex("INSERT INTO activity_logs(event,detail,created_at) VALUES(?,?,?)",(event,detail,stamp))
DEFAULT_SETTINGS = {"max_upload_mb":25,"ocr_language":"eng","default_variations":4,"preview_max_side":900,"external_api_consent":False,"diffusion_enabled":False}
def get_settings():
    s = dict(DEFAULT_SETTINGS)
    if current_user() is not None:
        row = q1("SELECT value FROM user_settings")
        if row: s.update(json.loads(row["value"]))
    else:
        for r in q("SELECT key,value FROM settings"): s[r["key"]] = json.loads(r["value"])
    return s
def set_settings(d):
    if current_user() is not None:
        merged = get_settings()
        merged.update({k:v for k,v in d.items() if k in DEFAULT_SETTINGS})
        row = q1("SELECT id FROM user_settings")
        if row: ex("UPDATE user_settings SET value=? WHERE id=?", (json.dumps(merged),row["id"]))
        else: ex("INSERT INTO user_settings(user_id,value) VALUES(?,?)", (current_user(),json.dumps(merged)))
    else:
        for k,v in d.items():
            if k in DEFAULT_SETTINGS: ex("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k,json.dumps(v)))
    return get_settings()

