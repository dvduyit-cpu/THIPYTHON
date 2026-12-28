from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse
from database import connect, create_table, MySQLConnection
import similarity
import activity
import argparse, csv, datetime, hashlib, io, json, os, re, secrets, socket, sqlite3, subprocess, threading, time, uuid, webbrowser, zipfile
ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"; DATA.mkdir(exist_ok=True)
DB=DATA/"exam.sqlite3"; EXAMS=json.loads((ROOT/"exams.json").read_text(encoding="utf-8"))
IMAGE="thi-python-grader:local"; DURATION=120*60
LOCK=threading.RLock(); GRADER_LOCK=threading.Lock(); PREVIEWS={}
LIMIT=60000

def source_hash(payload):
    return hashlib.sha256(json.dumps([payload['code1'],payload['code2']],ensure_ascii=False).encode('utf-8')).hexdigest()

def preview_result(row):
    with db() as c:
        preview=c.execute('SELECT * FROM previews WHERE token=?',(row['token'],)).fetchone()
    return decode_preview(row,preview)

def decode_preview(row,preview):
    if not preview:return None
    result=json.loads(preview['result'])
    return dict(result,checked_at=preview['checked_at'],source_hash=preview['source_hash'],matches_current=preview['source_hash']==source_hash(row))
def db():
    return connect()
def init():
    with db() as c:
        create_table(c)
        for row in c.execute('SELECT token,code1,code2 FROM attempts').fetchall():
            similarity.record_versions(c,row['token'],(row['code1'],row['code2']),baseline=True)
        c.execute("UPDATE attempts SET status='queued' WHERE status='grading'")
def iso(t): return datetime.datetime.fromtimestamp(t).strftime("%d/%m/%Y %H:%M:%S") if t else ""
def get(token):
    with db() as c: return c.execute("SELECT * FROM attempts WHERE token=?",(token,)).fetchone()
def expire():
    now=time.time()
    with db() as c: c.execute("UPDATE attempts SET status='queued',submitted=deadline WHERE status='active' AND deadline<=?",(now,))
def public(r,include_codes=True):
    keys=["mssv","name","exam","started","deadline","updated","submitted","status","score","final_score","error"]
    d={k:r[k] for k in keys}; d["remaining"]=max(0,int(r["deadline"]-time.time()+0.999))
    if include_codes: d.update({k:r[k] for k in ["code1","code2","json_data"]})
    return d
def lan_ip():
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1",80)); return s.getsockname()[0]
    except OSError:
        try:return socket.gethostbyname(socket.gethostname())
        except OSError:return "127.0.0.1"
def docker_grade(payload):
    name="thi-py-"+uuid.uuid4().hex
    cmd=["docker","run","--rm","-i","--name",name,"--network","none","--read-only","--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","64","--memory","192m","--cpus","1","--tmpfs","/tmp:rw,nosuid,nodev,size=32m,mode=1777","--user","65534:65534",IMAGE]
    try:
        cp=subprocess.run(cmd,input=json.dumps({k:payload[k] for k in ("exam","code1","code2")},ensure_ascii=False),text=True,encoding="utf-8",capture_output=True,timeout=40)
        if cp.returncode!=0:
            raise RuntimeError("Không chạy được bộ kiểm thử cách ly. Kiểm tra Docker Desktop và image. "+cp.stderr[-400:])
        res=json.loads(cp.stdout)
        if not isinstance(res.get("items"),list) or not isinstance(res.get("score"),(int,float)) or not 0<=res["score"]<=10: raise RuntimeError("Kết quả kiểm thử không hợp lệ.")
        return res
    except FileNotFoundError: raise RuntimeError("Chưa cài Docker Desktop. Bài đã lưu, giảng viên có thể chấm lại sau.")
    except subprocess.TimeoutExpired:
        try: subprocess.run(["docker","rm","-f",name],capture_output=True,timeout=5)
        except Exception:pass
        raise RuntimeError("Bộ kiểm thử vượt thời gian hoặc mã nguồn không kết thúc. Cần giảng viên xem lại.")
    except (ValueError,KeyError) as e: raise RuntimeError("Không đọc được kết quả kiểm thử; cần giảng viên xem lại.") from e
def worker():
    while True:
        try:
            expire()
            with db() as c:
                row=c.execute("SELECT * FROM attempts WHERE status='queued' ORDER BY submitted LIMIT 1").fetchone()
                if row: c.execute("UPDATE attempts SET status='grading' WHERE token=?",(row["token"],))
            if row:
                try:
                    if not row["code1"].strip() and not row["code2"].strip():
                        result={"score":0,"items":[dict(x,earned=0,passed=False) for x in EXAMS[row["exam"]]["rubric"]]}
                    else:
                        with GRADER_LOCK: result=docker_grade(dict(row))
                    with db() as c: c.execute("UPDATE attempts SET status='graded',score=?,result=?,error='' WHERE token=?",(result["score"],json.dumps(result,ensure_ascii=False),row["token"]))
                except Exception as e:
                    with db() as c:c.execute("UPDATE attempts SET status='error',error=? WHERE token=?",(str(e)[:600],row["token"]))
            else: time.sleep(1)
        except Exception as e: print("Lỗi nền:",e); time.sleep(2)
class Handler(BaseHTTPRequestHandler):
    server_version="ThiPythonLAN/1.0"
    def send(self,data,status=200,ctype="application/json; charset=utf-8",filename=None):
        if isinstance(data,(dict,list)): data=json.dumps(data,ensure_ascii=False).encode()
        elif isinstance(data,str): data=data.encode("utf-8")
        self.send_response(status); self.send_header("Content-Type",ctype); self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store"); self.send_header("X-Content-Type-Options","nosniff");self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
        if filename:self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
        try:
            self.end_headers(); self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
            pass  # Reloading the page can close a request after its data was saved.
    def err(self,msg,code=400): self.send({"error":msg},code)
    def teacher(self):
        host=self.headers.get("Host","").split(":")[0]
        return self.client_address[0]=="127.0.0.1" and host in ("127.0.0.1","localhost")
    def body(self):
        n=int(self.headers.get("Content-Length","0"))
        if n<1 or n>400000: raise ValueError("Dữ liệu không hợp lệ hoặc quá lớn.")
        b=json.loads(self.rfile.read(n))
        if not isinstance(b,dict): raise ValueError("Dữ liệu không hợp lệ.")
        return b
    def student(self):
        expire()
        r=get(self.headers.get("X-Exam-Token",""))
        if r is None: raise ValueError("Phiên thi không tồn tại.")
        return r
    def static(self,name,typ): self.send((ROOT/"static"/name).read_bytes(),ctype=typ)
    def do_GET(self):
        try:
            path=urlparse(self.path).path
            if path=="/": return self.static("student.html","text/html; charset=utf-8")
            if path=="/teacher":
                if not self.teacher():return self.err("Trang giảng viên chỉ mở trên máy chủ.",403)
                return self.static("teacher.html","text/html; charset=utf-8")
            if path in ("/app.css","/student.js","/teacher.js"):
                return self.static(path[1:],"text/css; charset=utf-8" if path.endswith(".css") else "text/javascript; charset=utf-8")
            if path=="/api/exams": return self.send([{"id":k,"title":v["title"]} for k,v in EXAMS.items()])
            if path=="/api/session":
                r=self.student(); return self.send({"session":public(r),"preview":preview_result(r),"exam":{"blocks":EXAMS[r["exam"]]["blocks"],"json_name":EXAMS[r["exam"]]["config"][7]}})
            if path.startswith("/api/teacher/"):
                if not self.teacher(): return self.err("Không có quyền.",403)
                expire()
                with db() as c: rows=c.execute("SELECT * FROM attempts ORDER BY started DESC").fetchall()
                if path=='/api/teacher/activity' or re.fullmatch(r'/api/teacher/activity/[A-Za-z0-9_-]{1,100}',path):
                    selected=path.rsplit('/',1)[-1] if path!='/api/teacher/activity' else None
                    with db() as c:return self.send(activity.report(c,selected))
                if path.startswith('/api/teacher/activity/event/'):
                    event_id=path.rsplit('/',1)[-1]
                    with db() as c:
                        event=c.execute('''SELECT e.*,a.name,a.mssv,a.exam FROM activity_events e
                            INNER JOIN attempts a ON a.token=e.token WHERE e.event_id=?''',(event_id,)).fetchone()
                    if event is None:return self.err('Không tìm thấy sự kiện.',404)
                    return self.send(dict(event,metadata=json.loads(event['metadata'])))
                if path=='/api/teacher/similarity':
                    with db() as c:return self.send(similarity.report(c,rows))
                if path.startswith('/api/teacher/compare/'):
                    ids=path.split('/')[-2:]
                    if len(ids)!=2 or any(not re.fullmatch(r'[0-9a-f]{32}',key) for key in ids):
                        return self.err('Không tìm thấy phiên bản mã.',404)
                    with db() as c:
                        versions=c.execute('''SELECT h.*,a.mssv,a.name,a.exam FROM code_history h
                            INNER JOIN attempts a ON a.token=h.token
                            WHERE h.revision_id IN (?,?)''',tuple(ids)).fetchall()
                    found={r['revision_id']:dict(r) for r in versions}
                    if any(key not in found for key in ids):return self.err('Không tìm thấy phiên bản mã.',404)
                    return self.send({'left':found[ids[0]],'right':found[ids[1]]})
                if path=="/api/teacher/list":
                    with db() as c:
                        previews={p['token']:p for p in c.execute('SELECT * FROM previews').fetchall()}
                    result=[]
                    for r in rows:
                        preview=decode_preview(r,previews.get(r['token']))
                        summary={k:preview[k] for k in ('score','checked_at','matches_current')} if preview else None
                        result.append(dict(public(r,False),token=r['token'],note=r['note'],preview=summary))
                    return self.send({"url":f"http://{lan_ip()}:{self.server.server_port}","rows":result})
                if path=="/api/teacher/csv":
                    buf=io.StringIO(); w=csv.writer(buf);w.writerow(["MSSV","Họ tên","Mã đề","Bắt đầu","Hạn nộp","Nộp bài","Trạng thái","Điểm tự động","Điểm cuối","Ghi chú"])
                    def safe(x):return "'"+x if isinstance(x,str) and x.startswith(("=","+","-","@","\t","\r")) else x
                    for r in rows:w.writerow([safe(r["mssv"]),safe(r["name"]),r["exam"],iso(r["started"]),iso(r["deadline"]),iso(r["submitted"]),r["status"],r["score"],r["final_score"] if r["final_score"] is not None else r["score"],safe(r["note"])])
                    return self.send(buf.getvalue().encode("utf-8-sig"),ctype="text/csv; charset=utf-8",filename="Bang_diem_Python.csv")
                if path=="/api/teacher/zip":
                    b=io.BytesIO()
                    with zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED) as z:
                        for r in rows:
                            folder=re.sub(r"[^\w.-]","_",r["mssv"]+"_"+r["name"])[:100].strip(".")+"_"+r["exam"]+"_"+r["token"][:6]
                            z.writestr(folder+"/bai1.py",r["code1"]);z.writestr(folder+"/bai2.py",r["code2"])
                            if r["json_data"].strip():z.writestr(folder+"/"+EXAMS[r["exam"]]["config"][7],r["json_data"])
                            z.writestr(folder+"/ket_qua.json",json.dumps({k:r[k] for k in ["mssv","name","exam","status","score","final_score","note","result","error"]},ensure_ascii=False,indent=2))
                    return self.send(b.getvalue(),ctype="application/zip",filename="Bai_lam_Python.zip")
                if path.startswith("/api/teacher/detail/"):
                    r=get(path.rsplit("/",1)[-1])
                    if not r:return self.err("Không tìm thấy.",404)
                    return self.send(dict(public(r),token=r["token"],note=r["note"],preview=preview_result(r),rubric=EXAMS[r["exam"]]["rubric"],result=json.loads(r["result"]) if r["result"] else None))
            return self.err("Không tìm thấy.",404)
        except (ValueError,KeyError) as e:return self.err(str(e))
        except Exception as e: print(e);return self.err("Lỗi máy chủ.",500)
    def do_POST(self):
        try:
            path=urlparse(self.path).path
            if self.headers.get("Origin") and urlparse(self.headers["Origin"]).netloc!=self.headers.get("Host"):return self.err("Yêu cầu không hợp lệ.",403)
            if self.headers.get("Content-Type","").split(";")[0]!="application/json":return self.err("Yêu cầu JSON.",415)
            b=self.body()
            if path=='/api/activity':
                r=self.student()
                if r['status']!='active':return self.err('Bài đã khóa hoặc hết thời gian.',409)
                metadata=activity.validate_paste(b,LIMIT)
                with db() as c:
                    activity.insert(c,r['token'],b['question'],'paste',b['code_before'],b['code_after'],metadata,b['event_id'])
                return self.send({'ok':True,'event_id':b['event_id']})
            if path=="/api/start":
                name=str(b.get("name","")).strip(); mssv=str(b.get("mssv","")).strip(); exam=b.get("exam")
                if not name or len(name)>100 or not re.fullmatch(r"[\w.-]{2,40}",mssv) or exam not in EXAMS: return self.err("Vui lòng nhập họ tên, MSSV hợp lệ và chọn đề.")
                token=secrets.token_urlsafe(32); now=time.time()
                with db() as c:
                    try:c.execute("INSERT INTO attempts(token,mssv,name,exam,started,deadline,updated,status,code1,code2,json_data,note,error) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(token,mssv,name,exam,now,now+DURATION,now,"active","","","","",""))
                    except sqlite3.IntegrityError:return self.err("MSSV đã có bài thi. Liên hệ giảng viên nếu mất phiên.",409)
                return self.send({"token":token})
            if path in ("/api/save","/api/submit","/api/preview"):
                r=self.student()
                if r["status"]!="active":return self.err("Bài đã khóa hoặc hết thời gian.",409)
                vals=[b.get(k,"") for k in ("code1","code2","json_data")]
                if any(not isinstance(x,str) or len(x.encode("utf-8"))>LIMIT for x in vals):return self.err("Mỗi ô tối đa 60 KB.")
                now=time.time()
                with db() as c:
                    if isinstance(c,sqlite3.Connection):c.execute('BEGIN IMMEDIATE')
                    suffix=' FOR UPDATE' if isinstance(c,MySQLConnection) else ''
                    before=c.execute('SELECT * FROM attempts WHERE token=?'+suffix,(r['token'],)).fetchone()
                    now=time.time()
                    n=c.execute("UPDATE attempts SET code1=?,code2=?,json_data=?,updated=?,status=?,submitted=? WHERE token=? AND status='active' AND deadline>?",(*vals,now,"queued" if path=="/api/submit" else "active",now if path=="/api/submit" else None,r["token"],now)).rowcount
                    if not n:return self.err("Đã hết giờ.",409)
                    similarity.record_versions(c,r['token'],vals[:2])
                    activity.record_changes(c,r['token'],before,vals[:2])
                if path=="/api/preview":
                    # Limit frequent runs; final grading always uses the submitted snapshot.
                    with LOCK:
                        if time.time()-PREVIEWS.get(r["token"],0)<20:return self.err("Vui lòng chờ 20 giây giữa hai lần kiểm thử.",429)
                        PREVIEWS[r["token"]]=time.time()
                    if not GRADER_LOCK.acquire(blocking=False):return self.err("Máy chấm đang bận, vui lòng thử lại sau.",429)
                    try:
                        payload=dict(exam=r['exam'],code1=vals[0],code2=vals[1])
                        res=docker_grade(payload)
                        result=dict(res,passed=sum(i['passed'] for i in res['items']),total=len(res['items']))
                        checked_at=time.time(); fingerprint=source_hash(payload)
                        with db() as c:
                            c.execute('DELETE FROM previews WHERE token=?',(r['token'],))
                            c.execute('INSERT INTO previews(token,source_hash,checked_at,result) VALUES(?,?,?,?)',(r['token'],fingerprint,checked_at,json.dumps(result,ensure_ascii=False)))
                        return self.send(dict(result,checked_at=checked_at,source_hash=fingerprint,matches_current=True))
                    except Exception as e:return self.err(str(e),503)
                    finally:GRADER_LOCK.release()
                return self.send({"ok":True,"updated":now})
            if path.startswith("/api/teacher/"):
                if not self.teacher():return self.err("Không có quyền.",403)
                r=get(b.get("token",""))
                if not r:return self.err("Không tìm thấy bài thi.",404)
                if path=="/api/teacher/retry":
                    with db() as c:
                        if r["status"] not in ("error","graded"):return self.err("Bài chưa thể chấm lại.")
                        c.execute("UPDATE attempts SET status='queued',error='',score=NULL,result=NULL WHERE token=?",(r["token"],))
                elif path=="/api/teacher/final":
                    val=b.get("score")
                    if r["status"] not in ("graded","error"):return self.err("Chỉ xác nhận điểm sau khi nộp và chấm xong.")
                    if not isinstance(val,(float,int)) or not 0<=val<=10:return self.err("Điểm từ 0 đến 10.")
                    with db() as c:c.execute("UPDATE attempts SET final_score=?,note=? WHERE token=?",(round(float(val),2),str(b.get("note",""))[:1000],r["token"]))
                else:return self.err("Không tìm thấy.",404)
                return self.send({"ok":True})
            return self.err("Không tìm thấy.",404)
        except (ValueError,TypeError,KeyError) as e:return self.err(str(e))
        except Exception as e: print(e);return self.err("Lỗi máy chủ.",500)
def main():
    p=argparse.ArgumentParser();p.add_argument("--port",type=int,default=8080);p.add_argument("--no-browser",action="store_true"); args=p.parse_args()
    init(); threading.Thread(target=worker,daemon=True).start()
    addr=f"http://127.0.0.1:{args.port}/teacher"; print("Trang giảng viên:",addr,flush=True);print("Sinh viên:",f"http://{lan_ip()}:{args.port}",flush=True)
    server=ThreadingHTTPServer(("0.0.0.0",args.port),Handler)
    if not args.no_browser:threading.Timer(.7,lambda:webbrowser.open(addr)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=="__main__":main()
