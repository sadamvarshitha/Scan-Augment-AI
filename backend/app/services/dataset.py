"""Leakage-safe local dataset ZIP builder and dataset checks."""
import csv, hashlib, io, json, zipfile
from pathlib import Path
import cv2

def split_documents(doc_ids, train=70, validation=15, test=15):
    vals = [float(train), float(validation), float(test)]
    if any(v < 0 for v in vals) or abs(sum(vals)-100) > 1e-6:
        raise ValueError("Train, validation, and test percentages must be non-negative and total 100.")
    cut1, cut2 = vals[0]/100, (vals[0]+vals[1])/100
    result = {}
    for did in sorted(set(int(x) for x in doc_ids)):
        n = int.from_bytes(hashlib.sha256(f"scanaugment:{did}".encode()).digest()[:8], "big") / 2**64
        result[did] = "train" if n < cut1 else ("validation" if n < cut2 else "test")
    return result

def _verified(doc):
    return bool(doc and doc.get("ground_truth") and doc.get("ground_truth_verified"))

def validate(rows, docs, splits):
    issues=[]; hashes={}; doc_splits={}; items=0
    for r in rows:
        did=r.get("document_id"); d=docs.get(did)
        if not d: issues.append({"type":"wrong_image_text_link","id":r.get("id"),"message":"Source document is missing."}); continue
        if not _verified(d): issues.append({"type":"missing_verified_ground_truth","id":did,"message":"Document has no verified ground truth."})
        required=("id","document_id","mode","preset","path","params","techniques","seed","created_at")
        missing=[k for k in required if k not in r or r.get(k) is None]
        if missing: issues.append({"type":"missing_metadata","id":r.get("id"),"message":"Missing metadata fields: "+", ".join(missing)})
        if not d.get("filename") or not d.get("page"): issues.append({"type":"missing_metadata","id":did,"message":"Source document filename or page metadata is missing."})
        split=splits.get(did)
        if not split: issues.append({"type":"missing_split","id":did,"message":"Source document has no split assignment."})
        for label, p in (("original",d.get("path")),("augmented",r.get("path"))):
            if not p or not Path(p).is_file(): issues.append({"type":"missing_image","id":r.get("id"),"message":f"{label} image is missing."}); continue
            try:
                raw=Path(p).read_bytes(); digest=hashlib.sha256(raw).hexdigest()
                if not raw or cv2.imdecode(__import__("numpy").frombuffer(raw,dtype="uint8"),cv2.IMREAD_UNCHANGED) is None:
                    issues.append({"type":"invalid_file","id":r.get("id"),"message":f"{label} image is invalid."})
                if digest in hashes and (hashes[digest][0:2] != (did,label) or label != "original"): issues.append({"type":"duplicate_image","id":r.get("id"),"message":f"Image duplicates {hashes[digest][1]} for document {hashes[digest][0]}."})
                else: hashes[digest]=(did,label,r.get("id"))
            except OSError: issues.append({"type":"missing_image","id":r.get("id"),"message":f"{label} image cannot be read."})
        if not r.get("id") or not d.get("id"): issues.append({"type":"inconsistent_ids","id":did,"message":"Image/document ID is missing."})
        items += 1
        if did in doc_splits and doc_splits[did] != split: issues.append({"type":"data_leakage","id":did,"message":"One document appears in multiple splits."})
        doc_splits[did]=split
    counts={k:0 for k in ("train","validation","test")}
    for split in doc_splits.values():
        if split in counts: counts[split]+=1
    return {"valid":not issues,"documents":len(doc_splits),"items":items,"issues":issues,"issue_count":len(issues),"documents_per_split":counts,"leakage":not any(x["type"]=="data_leakage" for x in issues)}

def build_zip(zip_path, rows, docs, ocr_by_gen=None, train=70, validation=15, test=15):
    """Export verified source documents only; every variant follows its source split."""
    ocr_by_gen=ocr_by_gen or {}
    kept=[r for r in rows if _verified(docs.get(r.get("document_id")))]
    mapping=split_documents([r["document_id"] for r in kept],train,validation,test)
    report=validate(kept,docs,mapping)
    meta=[]
    with zipfile.ZipFile(zip_path,"w",zipfile.ZIP_DEFLATED) as z:
        legacy=set()
        for r in kept:
            d=docs[r["document_id"]]; did=d["id"]; sid=mapping[did]
            op=f"original/doc_{did:05d}.png"; ap=f"augmented/gen_{r['id']:06d}.png"
            if did not in legacy and Path(d["path"]).is_file():
                z.write(d["path"],op); z.write(d["path"],f"images/original/doc_{did:05d}.png")
                z.writestr(f"ground_truth/doc_{did:05d}.txt",d["ground_truth"])
                z.write(d["path"],f"splits/{sid}/original/doc_{did:05d}.png")
                z.writestr(f"splits/{sid}/ground_truth/doc_{did:05d}.txt",d["ground_truth"])
                legacy.add(did)
            if Path(r["path"]).is_file():
                z.write(r["path"],ap); z.write(r["path"],f"images/augmented/gen_{r['id']:06d}.png")
                z.write(r["path"],f"splits/{sid}/augmented/gen_{r['id']:06d}.png")
            o=ocr_by_gen.get(r["id"],{})
            if o.get("text") is not None: z.writestr(f"ocr_predictions/gen_{r['id']:06d}.txt",o["text"])
            meta.append({"generated_id":r["id"],"source_document_id":did,"source_filename":d["filename"],"page":d["page"],"original_image":op,"augmented_image":ap,"mode":r["mode"],"preset":r["preset"],"seed":r["seed"],"techniques":json.loads(r["techniques"] or "[]"),"parameters":json.loads(r["params"] or "{}"),"has_ground_truth":True,"ground_truth_verified":True,"split":sid,"ocr_cer":o.get("cer"),"ocr_wer":o.get("wer")})
        csvbuf=io.StringIO(); cols=["generated_id","source_document_id","source_filename","page","original_image","augmented_image","mode","preset","seed","techniques","parameters","has_ground_truth","ground_truth_verified","split","ocr_cer","ocr_wer"]
        writer=csv.DictWriter(csvbuf,fieldnames=cols); writer.writeheader()
        for m in meta: writer.writerow({**m,"techniques":";".join(m["techniques"]),"parameters":json.dumps(m["parameters"])})
        metadata=json.dumps({"items":meta,"validation":report,"split_percentages":{"train":train,"validation":validation,"test":test}},indent=2)
        z.writestr("metadata/dataset_metadata.json",metadata); z.writestr("metadata/augmentation_metadata.csv",csvbuf.getvalue())
        z.writestr("metadata.json",json.dumps(meta,indent=2)); z.writestr("metadata.csv",csvbuf.getvalue())
        z.writestr("README.txt","ScanAugment AI dataset\nOnly documents with verified ground truth are exported.\nAll variants of a source document share a split.\n\noriginal/: original scanned pages\naugmented/: degraded images\nground_truth/: verified reference text\nocr_predictions/: OCR output when available\nmetadata/: dataset and augmentation metadata\nsplits/: train, validation and test folders grouped by source document\n")
    return len(meta)
