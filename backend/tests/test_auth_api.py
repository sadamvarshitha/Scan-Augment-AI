"""Auth, isolation, and persistence regression tests. Run: py -3.14 tests/test_auth_api.py"""
import os, tempfile, unittest, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["SCANAUGMENT_DATA"] = tempfile.mkdtemp(prefix="scanaugment-auth-test-")
os.environ["SCANAUGMENT_SECRET_KEY"] = "test-only-secret-key-that-is-long-enough-for-HS256"
from fastapi.testclient import TestClient
from app.main import app
from app import db, auth
from app.services import dataset, alignment

class AuthApiTests(unittest.TestCase):
    def setUp(self):
        auth._attempts.clear()
        self.a=TestClient(app); self.b=TestClient(app)
        suffix=uuid.uuid4().hex[:8]
        self.user={"full_name":"Alice Example","email":f"alice-{suffix}@example.test","username":"alice-"+suffix,"password":"CorrectHorseBattery1!","confirm_password":"CorrectHorseBattery1!","terms_accepted":True}
        self.signup=self.a.post("/api/auth/register",json=self.user)
        self.assertEqual(self.signup.status_code,200,self.signup.text)
        self.uid=self.signup.json()["user"]["id"]
    def tearDown(self): self.a.close(); self.b.close()
    def test_auth_hash_logout_login_and_persistence(self):
        self.assertEqual(self.b.get("/api/documents").status_code,401)
        hashed=db.q1("SELECT password_hash FROM users WHERE id=?",(self.uid,))["password_hash"]
        self.assertNotEqual(hashed,self.user["password"]); self.assertTrue(hashed.startswith("$argon2"))
        bad=self.b.post("/api/auth/login",json={"identifier":self.user["username"],"password":"wrong"})
        self.assertEqual(bad.status_code,401)
        dup=self.b.post("/api/auth/register",json={**self.user,"username":"another"})
        self.assertEqual(dup.status_code,409)
        d=self.a.post("/api/documents/sample",json={"kind":"lease"}).json(); did=d["id"]
        self.assertEqual(len(self.a.get("/api/documents").json()),1)
        other={**self.user,"full_name":"Bob Example","email":"bob-"+uuid.uuid4().hex[:8]+"@example.test","username":"bob-"+uuid.uuid4().hex[:8]}
        self.assertEqual(self.b.post("/api/auth/register",json=other).status_code,200)
        self.assertEqual(self.b.get("/api/documents").json(),[])
        self.a.put("/api/settings",json={"ocr_language":"fra"})
        self.assertEqual(self.a.get("/api/settings").json()["ocr_language"],"fra")
        self.assertEqual(self.b.get("/api/settings").json()["ocr_language"],"eng")
        self.assertEqual(self.b.get(f"/api/documents/{did}").status_code,404)
        self.assertEqual(self.b.get(f"/api/documents/{did}/image").status_code,404)
        # Saved data remains after logout and a fresh login using the same credentials.
        self.assertEqual(self.a.post("/api/auth/logout",json={"refresh_token":self.signup.json()["refresh_token"]}).status_code,200)
        self.assertEqual(self.a.get("/api/documents").status_code,401)
        again=self.a.post("/api/auth/login",json={"identifier":self.user["email"],"password":self.user["password"]})
        self.assertEqual(again.status_code,200)
        db.init()
        self.assertEqual(self.a.get("/api/documents").json()[0]["id"],did)
        # Duplicate username is rejected independently of email.
        u2={**self.user,"email":"alice2@example.test"}
        self.assertEqual(self.b.post("/api/auth/register",json=u2).status_code,409)
    def test_ground_truth_requires_verification_for_metrics(self):
        d=self.a.post("/api/documents/sample",json={"kind":"lease"}).json(); did=d["id"]
        self.a.put(f"/api/documents/{did}/ground_truth",json={"text":"corrected reference","verified":False})
        doc=self.a.get(f"/api/documents/{did}").json()
        self.assertFalse(doc["ground_truth_verified"])
        self.assertEqual(db.q1("SELECT ground_truth_verified FROM documents WHERE id=?",(did,))["ground_truth_verified"],0)
        result=self.a.post("/api/ocr/run",json={"kind":"document","id":did,"engine":"tesseract_auto"}).json()
        self.assertIsNone(result["cer"])
        self.a.put(f"/api/documents/{did}/ground_truth",json={"text":"corrected reference","verified":True})
        self.assertTrue(self.a.get(f"/api/documents/{did}").json()["ground_truth_verified"])
        result=self.a.post("/api/ocr/run",json={"kind":"document","id":did,"engine":"tesseract_auto"}).json()
        self.assertIsNotNone(result["cer"])
    def test_token_validation_and_source_split(self):
        bad=TestClient(app,headers={"Authorization":"Bearer not-a-token"})
        self.assertEqual(bad.get("/api/dashboard").status_code,401); bad.close()
        splits=dataset.split_documents(range(1,101))
        self.assertEqual(set(splits),set(range(1,101)))
        self.assertEqual(set(splits.values()),{"train","validation","test"})
        self.assertEqual(dataset.split_documents([17,17])[17],dataset.split_documents([17])[17])
    def test_expired_token_and_password_reset(self):
        import time, contextlib, io, re
        expired=auth._token({"sub":self.uid,"typ":"access","iat":int(time.time())-100,"exp":int(time.time())-1})
        c=TestClient(app,headers={"Authorization":"Bearer "+expired})
        self.assertEqual(c.get("/api/dashboard").status_code,401); c.close()
        output=io.StringIO()
        with contextlib.redirect_stdout(output): response=self.a.post("/api/auth/forgot-password",json={"email":self.user["email"]})
        self.assertEqual(response.status_code,200); self.assertNotIn("token",response.json())
        match=re.search(r"token=(\S+)",output.getvalue()); self.assertIsNotNone(match)
        reset=self.a.post("/api/auth/reset-password",json={"token":match.group(1),"password":"NewCorrectHorse2!"})
        self.assertEqual(reset.status_code,200,reset.text)
        self.assertEqual(self.a.post("/api/auth/login",json={"identifier":self.user["email"],"password":"NewCorrectHorse2!"}).status_code,200)
    def test_browser_image_cookie_renews_after_access_expiry(self):
        import time
        d=self.a.post("/api/documents/sample",json={"kind":"lease"}).json()
        expired=auth._token({"sub":self.uid,"typ":"access","iat":int(time.time())-100,"exp":int(time.time())-1})
        self.a.cookies.set("scanaugment_access",expired)
        r=self.a.get(f"/api/documents/{d['id']}/image")
        self.assertEqual(r.status_code,200,r.text[:100]); self.assertIn("scanaugment_access",r.headers.get("set-cookie",""))
    def test_delete_account_removes_workspace_files_and_rows(self):
        from pathlib import Path
        d=self.a.post("/api/documents/sample",json={"kind":"lease"}).json(); path=Path(d["path"])
        self.assertTrue(path.exists()); r=self.a.delete("/api/auth/account"); self.assertEqual(r.status_code,200,r.text)
        self.assertIsNone(db.q1("SELECT id FROM users WHERE id=?",(self.uid,)))
        self.assertFalse(path.exists()); self.assertEqual(self.a.get("/api/documents").status_code,401)
    def test_character_and_word_error_alignment(self):
        chars=alignment.align("cat sat","cat xat","char")
        self.assertTrue(any(x["tag"]=="replace" for x in chars))
        words=alignment.align("the cat sat","the dog sat","word")
        self.assertTrue(any(x["tag"]=="replace" and x["reference"]=="cat" and x["prediction"]=="dog" for x in words))
        self.assertEqual("".join(x["reference"] for x in alignment.align("a b","a b","word")),"a b")
    def test_dataset_validation_reports_broken_inputs(self):
        docs={1:{"id":1,"path":"missing-original.png","ground_truth":"","ground_truth_verified":0}}
        rows=[{"id":None,"document_id":1,"path":"missing-augmented.png"}]
        report=dataset.validate(rows,docs,{})
        kinds={x["type"] for x in report["issues"]}
        self.assertIn("missing_image",kinds); self.assertIn("missing_verified_ground_truth",kinds); self.assertIn("missing_split",kinds)
    def test_authenticated_end_to_end_workflow_and_exports(self):
        from fixtures import make,TEXT
        import cv2
        ok,encoded=cv2.imencode(".png",make()["clean_large"]); self.assertTrue(ok)
        uploaded=self.a.post("/api/documents/upload",files=[("files",("known_text.png",encoded.tobytes(),"image/png"))])
        self.assertEqual(uploaded.status_code,200,uploaded.text); d=uploaded.json()["documents"][0]; did=d["id"]
        self.assertIsNone(d.get("ground_truth"))
        self.assertEqual(self.a.put(f"/api/documents/{did}/ground_truth",json={"text":TEXT,"verified":True}).status_code,200)
        self.assertEqual(self.a.post("/api/ocr/run",json={"kind":"document","id":did,"engine":"tesseract_auto"}).status_code,200)
        compared=self.a.post("/api/ocr/compare",json={"kind":"document","id":did})
        self.assertEqual(compared.status_code,200,compared.text)
        self.assertTrue(any(x["engine"]=="paddleocr" and x["status"]=="not installed" for x in compared.json()["results"]))
        self.assertEqual(self.a.get(f"/api/documents/{did}/analyze").status_code,200)
        started=self.a.post("/api/augment/generate",json={"document_ids":[did],"mode":"preset","preset":"old_legal","count":1,"ocr_engine":"tesseract_auto"})
        self.assertEqual(started.status_code,200,started.text); jid=started.json()["job_id"]
        import time
        job=None
        for _ in range(120):
            job=self.a.get(f"/api/jobs/{jid}").json()
            if job["status"]!="running": break
            time.sleep(.25)
        self.assertEqual(job["status"],"done",job)
        gid=job["result"]["generated_ids"][0]
        self.assertTrue(self.a.get("/api/ocr/results",params={"kind":"generated","ref_id":gid}).json())
        validation=self.a.get("/api/dataset/validate").json()
        self.assertEqual(validation["valid"],True,validation)
        ds=self.a.post("/api/dataset/build",json={"document_ids":[did],"train":70,"validation":15,"test":15})
        self.assertEqual(ds.status_code,200,ds.text); export_id=ds.json()["id"]
        z=self.a.get(f"/api/exports/{export_id}/download"); self.assertEqual(z.status_code,200); self.assertTrue(z.content.startswith(b"PK"))
        rp=self.a.post("/api/reports/generate",json={"document_id":did})
        self.assertEqual(rp.status_code,200,rp.text); self.assertTrue(self.a.get(f"/api/exports/{rp.json()['id']}/download").content.startswith(b"%PDF"))
        self.assertEqual(self.a.post("/api/auth/logout",json={"refresh_token":self.signup.json()["refresh_token"]}).status_code,200)
        relog=self.a.post("/api/auth/login",json={"identifier":self.user["username"],"password":self.user["password"]})
        self.assertEqual(relog.status_code,200)
        db.init() # close and reopen the same on-disk SQLite database
        self.assertTrue(any(x["id"]==did for x in self.a.get("/api/documents").json()))
        self.assertTrue(any(x["id"]==gid for x in self.a.get("/api/generated").json()))
        # A separate backend process reads the same DB after a restart.
        import socket, subprocess, urllib.request, urllib.error
        sock=socket.socket(); sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]; sock.close()
        proc=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port",str(port)],cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),env=os.environ.copy(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            ready=False
            for _ in range(60):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health",timeout=1) as response:
                        if response.status==200: ready=True; break
                except Exception: time.sleep(.25)
            self.assertTrue(ready,"backend subprocess did not start")
            req=urllib.request.Request(f"http://127.0.0.1:{port}/api/dashboard",headers={"Authorization":"Bearer "+relog.json()["access_token"]})
            with urllib.request.urlopen(req,timeout=3) as response: persisted=__import__("json").load(response)
            self.assertGreaterEqual(persisted["documents"],1); self.assertGreaterEqual(persisted["generated"],1)
        finally:
            proc.terminate(); proc.wait(timeout=10)
        self.assertEqual(self.b.post("/api/auth/register",json={**self.user,"email":"isolation-"+uuid.uuid4().hex[:8]+"@example.test","username":"iso-"+uuid.uuid4().hex[:8]}).status_code,200)
        for path in (f"/api/documents/{did}",f"/api/documents/{did}/ground_truth",f"/api/generated/{gid}/image",f"/api/exports/{export_id}/download"):
            self.assertEqual(self.b.get(path).status_code,404,path)
        self.assertEqual(self.b.get("/api/ocr/results",params={"kind":"document","ref_id":did}).status_code,404)
        self.assertEqual(self.b.post("/api/dataset/build",json={"document_ids":[did]}).status_code,404)
        self.assertEqual(self.b.post("/api/reports/generate",json={"document_id":did}).status_code,404)

if __name__=="__main__":
    unittest.main(verbosity=2)

