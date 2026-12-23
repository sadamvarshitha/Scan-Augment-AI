"""Character and whitespace-preserving word alignment for OCR review."""
import difflib
import re

def align(reference, prediction, level="char"):
    if level not in ("char","word"):
        raise ValueError("level must be char or word")
    if level == "char":
        a,b=list(reference or ""),list(prediction or "")
    else:
        a=re.findall(r"\s+|\S+",reference or "")
        b=re.findall(r"\s+|\S+",prediction or "")
    matcher=difflib.SequenceMatcher(a=a,b=b,autojunk=False)
    return [{"tag":tag,"reference":"".join(a[i1:i2]),"prediction":"".join(b[j1:j2])}
            for tag,i1,i2,j1,j2 in matcher.get_opcodes()]
