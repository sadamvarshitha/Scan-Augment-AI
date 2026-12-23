"""Genuine CER / WER via Levenshtein alignment with substitution/deletion/insertion counts."""
import re
import numpy as np


def normalize_text(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "")).strip()


def _align(ref, hyp):
    """ref, hyp: 1-D int arrays. Returns (S, D, I). Vectorised row DP + python backtrace."""
    n, m = len(ref), len(hyp)
    dp = np.zeros((n + 1, m + 1), dtype=np.int32)
    dp[0, :] = np.arange(m + 1)
    ar = np.arange(m + 1, dtype=np.int32)
    for i in range(1, n + 1):
        cost = (ref[i - 1] != hyp).astype(np.int32) if m else np.zeros(0, np.int32)
        t = np.empty(m + 1, np.int32)
        t[0] = i
        if m:
            t[1:] = np.minimum(dp[i - 1, :-1] + cost, dp[i - 1, 1:] + 1)
        dp[i] = np.minimum.accumulate(t - ar) + ar          # resolves insertion chains
    S = D = I = 0
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i, j] == dp[i - 1, j - 1] + (ref[i - 1] != hyp[j - 1]):
            S += int(ref[i - 1] != hyp[j - 1]); i -= 1; j -= 1
        elif i > 0 and dp[i, j] == dp[i - 1, j] + 1:
            D += 1; i -= 1
        else:
            I += 1; j -= 1
    return S, D, I


def _result(S, D, I, n_ref):
    return {"substitutions": S, "deletions": D, "insertions": I, "reference_length": n_ref,
            "error_rate": (S + D + I) / n_ref if n_ref else None}


def cer(reference: str, hypothesis: str) -> dict:
    r, h = normalize_text(reference), normalize_text(hypothesis)
    if not r:
        return _result(0, 0, 0, 0)
    ra = np.array([ord(c) for c in r], np.int32); ha = np.array([ord(c) for c in h], np.int32)
    return _result(*_align(ra, ha), len(r))


def wer(reference: str, hypothesis: str) -> dict:
    r, h = normalize_text(reference).split(), normalize_text(hypothesis).split()
    if not r:
        return _result(0, 0, 0, 0)
    vocab = {w: i for i, w in enumerate(sorted(set(r) | set(h)))}
    ra = np.array([vocab[w] for w in r], np.int32); ha = np.array([vocab[w] for w in h], np.int32)
    return _result(*_align(ra, ha), len(r))


def evaluate(reference, hypothesis):
    """Returns None if there is no reference text (no accuracy is invented)."""
    if not reference or not normalize_text(reference):
        return None
    c, w = cer(reference, hypothesis), wer(reference, hypothesis)
    return {"cer": c["error_rate"], "wer": w["error_rate"], "cer_detail": c, "wer_detail": w}
