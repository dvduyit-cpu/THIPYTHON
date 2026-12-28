"""Runs exclusively inside the isolated grading container."""
import ast, contextlib, copy, io, json, os, re, subprocess, sys, tempfile
from pathlib import Path
from unittest.mock import patch

EXAMS=json.loads(Path(__file__).with_name("exams.json").read_text(encoding="utf-8"))
def grade(payload):
    exam=EXAMS[payload["exam"]]; B,S,base,method,count,fee,suffix,filename,label,first,second,samples=exam["config"]
    src1=payload.get("code1",""); src2=payload.get("code2","")
    scores={}; notes={}
    def chk(key, fn):
        try: scores[key]=bool(fn())
        except BaseException: scores[key]=False
    def invalid(fn,*args):
        try: fn(*args); return False
        except ValueError: return True
        except BaseException: return False
    def load(src):
        try:
            tree=ast.parse(src); ns={"__name__":"exam_submission"}
            filtered=ast.Module(body=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom,ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Assign,ast.AnnAssign))],type_ignores=[])
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), patch("builtins.input",side_effect=EOFError):
                exec(compile(filtered,"submission.py","exec"),ns)
            return tree,ns
        except BaseException: return ast.Module(body=[],type_ignores=[]),{}
    def run_script(source, inputs, existing=None):
        if not source.strip(): return "",False,None
        try:
            with tempfile.TemporaryDirectory() as td:
                p=Path(td); (p/"answer.py").write_text(source,encoding="utf-8")
                if existing is not None: (p/filename).write_text(json.dumps(existing,ensure_ascii=False),encoding="utf-8")
                with open(p/"out.txt","w+b") as out:
                    try:
                        child=subprocess.run([sys.executable,"-I","answer.py"],input=inputs.encode(),stdout=out,stderr=out,cwd=td,timeout=2)
                        ok=child.returncode==0
                    except subprocess.TimeoutExpired: ok=False
                    out.seek(0); result=out.read(200000).decode("utf-8","replace")
                try: saved=json.loads((p/filename).read_text(encoding="utf-8"))
                except Exception: saved=None
                return result,ok,saved
        except BaseException: return "",False,None
    def normalized(s): return re.sub(r"\s+"," ",s).strip().lower()
    sample=[dict(ma=m,ten=t,so_luong=n) for m,t,n in samples]
    t1,n1=load(src1); a=n1.get(B); b=n1.get(S)
    def obj(*args): return a(*args)
    def sub(*args): return b(*args)
    def has_attrs(o, **kwargs): return all(getattr(o,k,None)==v for k,v in kwargs.items())
    def ret(o): return getattr(o,method)()
    chk("1.a.1",lambda:isinstance(a,type))
    chk("1.a.2",lambda:has_attrs(obj("ABC","Tên",120),ma="ABC",ten="Tên",**{base:120}))
    chk("1.a.3",lambda:ret(obj("ABC","Tên",123.5))==123.5 and ret(obj("A","B",0))==0)
    chk("1.b.1",lambda:has_attrs(obj(" A "," B ",1),ma="A",ten="B") and invalid(a," ","B",1) and invalid(a,"A"," ",1))
    chk("1.b.2",lambda:invalid(a,"A","B",-1) and invalid(a,"A","B","x") and ret(obj("A","B",0))==0)
    chk("1.b.3",lambda:all(invalid(a,*x) for x in [("","B",1),("A","",1),("A","B",-1)]))
    chk("1.b.4",lambda:str(obj("A","B",1))=="A - B")
    chk("1.c.1",lambda:isinstance(b,type) and issubclass(b,a) and b is not a)
    def uses_super():
        cls=next(x for x in ast.walk(t1) if isinstance(x,ast.ClassDef) and x.name==S)
        return any(isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=="__init__" and isinstance(x.func.value,ast.Call) and isinstance(x.func.value.func,ast.Name) and x.func.value.func.id=="super" for x in ast.walk(cls))
    chk("1.c.2",uses_super)
    chk("1.c.3",lambda:has_attrs(sub("X","Y",1,2,3),**{count:2}) and invalid(b,"X","Y",1,-1,3) and invalid(b,"X","Y",1,1.5,3))
    chk("1.c.4",lambda:has_attrs(sub("X","Y",1,2,3.5),**{fee:3.5}) and invalid(b,"X","Y",1,2,-1) and invalid(b,"X","Y",1,2,"x"))
    chk("1.c.5",lambda:all(invalid(b,*args) for args in [("X","Y",1,-1,3),("X","Y",1,2,-1)]))
    chk("1.c.6",lambda:method in b.__dict__ and ret(sub("X","Y",100,3,25))==175 and ret(sub("X","Y",50,0,5))==50)
    out,ok,_=run_script(src1,"")
    def demo_args(cls,args):
        return any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id==cls and [getattr(x,"value",None) for x in n.args]==args for n in ast.walk(t1))
    chk("1.d.1",lambda:demo_args(B,first) and demo_args(S,second))
    # Output matching is tolerant of thousands separators and decimal .0.
    def output_has(row,total):
        s=normalized(out).replace(".","").replace(",","").replace(" ","")
        return row[0].lower() in s and row[1].lower().replace(" ","") in s and str(total) in s
    chk("1.d.2",lambda:ok and output_has(first,first[2]) and output_has(second,second[2]+second[3]*second[4]))
    t2,n2=load(src2)
    add=n2.get("them_"+suffix); find=n2.get("tim_"+suffix); update=n2.get("cap_nhat_"+suffix); delete=n2.get("xoa_"+suffix); total=n2.get("tong_so_luong"); save=n2.get("luu_json"); read=n2.get("doc_json")
    def fail_same(fn,ds,*args):
        prev=copy.deepcopy(ds); return fn(ds,*args) is False and ds==prev
    chk("2.a.1",lambda:fail_same(add,copy.deepcopy(sample),"","Tên",1) and fail_same(add,copy.deepcopy(sample),"X"," ",1))
    chk("2.a.2",lambda:fail_same(add,copy.deepcopy(sample),sample[0]["ma"],"Trùng",1))
    chk("2.a.3",lambda:all(fail_same(add,copy.deepcopy(sample),"NEW","Tên",v) for v in [-1,1.5,"2"]))
    def add_ok():
        ds=copy.deepcopy(sample)
        return add(ds,"NEW","Tên",0) is True and ds==sample+[dict(ma="NEW",ten="Tên",so_luong=0)] and fail_same(add,ds,"NEW","Tên",1)
    chk("2.a.4",add_ok)
    chk("2.b.1",lambda:callable(find) and find(copy.deepcopy(sample),sample[1]["ma"])==sample[1])
    chk("2.b.2",lambda:find(copy.deepcopy(sample),sample[0]["ma"])==sample[0] and find(copy.deepcopy(sample),"NOTFOUND") is None)
    chk("2.b.3",lambda:all(fail_same(update,copy.deepcopy(sample),sample[0]["ma"],x) for x in [-1,1.5,"2"]) and fail_same(update,copy.deepcopy(sample),"NOTFOUND",10))
    def update_ok():
        ds=copy.deepcopy(sample); expected=copy.deepcopy(sample); expected[1]["so_luong"]=0
        return update(ds,ds[1]["ma"],0) is True and ds==expected and fail_same(update,ds,"NOTFOUND",2)
    chk("2.b.4",update_ok)
    chk("2.c.1",lambda:callable(delete) and delete(copy.deepcopy(sample),sample[1]["ma"]) is True)
    def delete_ok():
        ds=copy.deepcopy(sample); return delete(ds,ds[1]["ma"]) is True and ds==[sample[0],sample[2]] and fail_same(delete,ds,"NOTFOUND")
    chk("2.c.2",delete_ok)
    chk("2.c.3",lambda:total([])==0 and total([dict(ma="X",ten="T",so_luong=8),dict(ma="Y",ten="T",so_luong=2)])==10)
    chk("2.c.4",lambda:total(copy.deepcopy(sample))==sum(x["so_luong"] for x in sample))
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"data.json"
        def save_ok():
            save(copy.deepcopy(sample),str(p)); return json.loads(p.read_text(encoding="utf-8"))==sample
        chk("2.d.1",save_ok)
        p.write_text(json.dumps(sample,ensure_ascii=False),encoding="utf-8")
        chk("2.d.2",lambda:read(str(p))==sample)
        chk("2.d.3",lambda:read(str(Path(td)/"missing.json"))==[])
        p.write_text("{invalid",encoding="utf-8")
        chk("2.d.4",lambda:invalid(read,str(p)))
    # Menu: exercise actual command-line program in an isolated temporary directory.
    key=sample[0]["ma"]
    menu_out,menu_ok,stored=run_script(src2,"2\n0\n",sample)
    s=normalized(menu_out)
    chk("2.e.1",lambda:menu_ok and key.lower() in s and stored==sample)
    chk("2.e.2",lambda:menu_ok and all(re.search(r"\b"+str(i)+r"\s*[.):-]",s) for i in range(7)) and s.count("0.")>=2)
    extra="EXAM987"
    o3,k3,v3=run_script(src2,f"1\n{extra}\nVat mau\n12\n2\n0\n",sample)
    chk("2.e.3",lambda:k3 and isinstance(v3,list) and any(x.get("ma")==extra and x.get("so_luong")==12 for x in v3) and normalized(o3).count(extra.lower())>=1)
    o4,k4,v4=run_script(src2,f"3\n{key}\n4\n{key}\n17\n0\n",sample)
    chk("2.e.4",lambda:k4 and isinstance(v4,list) and any(x.get("ma")==key and x.get("so_luong")==17 for x in v4) and normalized(sample[0]["ten"]) in normalized(o4))
    o5,k5,v5=run_script(src2,f"5\n{key}\n6\n0\n",sample)
    chk("2.e.5",lambda:k5 and v5==sample[1:] and str(sum(x["so_luong"] for x in sample[1:])) in o5)
    chk("2.e.6",lambda:menu_ok and stored==sample)
    o6,k6,v6=run_script(src2,"9\n1\nNEW\nTên\nabc\n0\n",sample)
    chk("2.f.1",lambda:k6 and v6==sample and any(x in normalized(o6) for x in ["không hợp lệ","sai","lỗi","invalid","phải"]))
    o7,k7,v7=run_script(src2,"3\nNOTFOUND\n0\n",sample)
    chk("2.f.2",lambda:k7 and v7==sample and any(x in normalized(o7) for x in ["không tìm","không tồn","không có","not found"]))
    result=[]
    for r in exam["rubric"]:
        passed=scores.get(r["id"],False)
        result.append(dict(r,earned=r["points"] if passed else 0,passed=passed,review=r["id"] in ["1.d.1","1.d.2","2.e.1","2.e.2","2.e.3","2.e.4","2.e.5","2.e.6","2.f.1","2.f.2"]))
    return {"score":round(sum(r["earned"] for r in result),2),"items":result}
if __name__=="__main__":
    payload=json.load(sys.stdin)
    # Grade output is kept separate from incidental student output.
    with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
        outcome=grade(payload)
    print(json.dumps(outcome,ensure_ascii=False))
