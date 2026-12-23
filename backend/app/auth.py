"""Password hashing, signed access tokens, and per-user authentication helpers."""
import base64, hashlib, hmac, json, os, secrets, time
from datetime import datetime, timezone
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
from . import db

_ph = PasswordHasher()

def _secret():
    value = os.getenv("SCANAUGMENT_SECRET_KEY", "")
    if len(value) < 32 or value == "replace-with-a-long-random-secret":
        if os.getenv("SCANAUGMENT_ALLOW_INSECURE_DEV", "").lower() not in ("1", "true", "yes"):
            raise RuntimeError("Set SCANAUGMENT_SECRET_KEY to a random secret of at least 32 characters.")
        value = "local-development-only-change-this-secret-32-bytes"
    return value.encode()

def _b64(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()

def _token(payload):
    head = _b64(b'{"alg":"HS256","typ":"JWT"}')
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    raw = f"{head}.{body}"
    sig = _b64(hmac.new(_secret(), raw.encode(), hashlib.sha256).digest())
    return f"{raw}.{sig}"

def decode_token(token, expected="access"):
    try:
        h, p, s = token.split(".")
        raw = f"{h}.{p}"
        sig = _b64(hmac.new(_secret(), raw.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, s):
            return None
        data = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
        if data.get("typ") != expected or int(data.get("exp", 0)) <= int(time.time()):
            return None
        if expected == "refresh" and not db.q1("SELECT id FROM refresh_tokens WHERE jti=? AND user_id=? AND expires_at>?", (data.get("jti"), data.get("sub"), db.now())):
            return None
        return data
    except Exception:
        return None

def issue(user_id, remember=False):
    now = int(time.time())
    access_minutes = max(5, int(os.getenv("SCANAUGMENT_ACCESS_TOKEN_MINUTES", "30")))
    refresh_days = max(1, int(os.getenv("SCANAUGMENT_REFRESH_TOKEN_DAYS", "14")))
    if remember: refresh_days=max(refresh_days,30)
    jti = secrets.token_urlsafe(24)
    expires = datetime.fromtimestamp(now + refresh_days * 86400, timezone.utc).isoformat(timespec="seconds")
    db.ex("INSERT INTO refresh_tokens(jti,user_id,expires_at,created_at) VALUES(?,?,?,?)", (jti, user_id, expires, db.now()))
    return {"access_token": _token({"sub": user_id, "typ": "access", "iat": now, "exp": now + access_minutes * 60}),
            "refresh_token": _token({"sub": user_id, "typ": "refresh", "jti": jti, "remember": bool(remember), "iat": now, "exp": now + refresh_days * 86400}),
            "token_type": "bearer", "expires_in": access_minutes * 60, "refresh_expires_in": refresh_days*86400, "remembered": bool(remember)}

def access_token(user_id):
    now=int(time.time()); minutes=max(5,int(os.getenv("SCANAUGMENT_ACCESS_TOKEN_MINUTES","30")))
    return _token({"sub":user_id,"typ":"access","iat":now,"exp":now+minutes*60})

def hash_password(password):
    return _ph.hash(password)

def check_password(encoded, password):
    try:
        return _ph.verify(encoded, password)
    except (VerifyMismatchError, VerificationError, ValueError):
        return False

def public_user(row):
    if not row: return None
    return {"id": row["id"], "full_name": row["full_name"], "email": row["email"], "username": row["username"], "created_at": row["created_at"]}

def send_reset_email(email, token):
    """Send reset instructions when SMTP is configured; return False for local-dev logging."""
    host=os.getenv("SCANAUGMENT_SMTP_HOST","").strip()
    sender=os.getenv("SCANAUGMENT_SMTP_FROM","").strip()
    if not host or not sender: return False
    import smtplib
    from email.message import EmailMessage
    from urllib.parse import quote
    app_url=os.getenv("SCANAUGMENT_APP_URL","http://localhost:5173").rstrip("/")
    msg=EmailMessage(); msg["Subject"]="ScanAugment AI password reset"; msg["From"]=sender; msg["To"]=email
    msg.set_content(f"Use this link to set a new password (expires soon): {app_url}/reset-password?token={quote(token)}\nIf you did not request this, ignore this email.")
    port=int(os.getenv("SCANAUGMENT_SMTP_PORT","587"))
    with smtplib.SMTP(host,port,timeout=15) as smtp:
        smtp.starttls()
        user=os.getenv("SCANAUGMENT_SMTP_USER",""); password=os.getenv("SCANAUGMENT_SMTP_PASSWORD","")
        if user: smtp.login(user,password)
        smtp.send_message(msg)
    return True

# Small per-process rate limiter. Database uniqueness remains the authority for account duplication.
_attempts = {}
def rate_limited(key, limit=8, period=300):
    now = time.time(); recent = [t for t in _attempts.get(key, []) if now - t < period]
    if len(recent) >= limit: return True
    recent.append(now); _attempts[key] = recent
    return False

def new_reset(user_id):
    token = secrets.token_urlsafe(32); digest = hashlib.sha256(token.encode()).hexdigest()
    expires = datetime.fromtimestamp(time.time() + int(os.getenv("SCANAUGMENT_RESET_TOKEN_MINUTES", "30")) * 60, timezone.utc).isoformat(timespec="seconds")
    db.ex("INSERT INTO password_reset_tokens(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)", (digest, user_id, expires, db.now()))
    return token
