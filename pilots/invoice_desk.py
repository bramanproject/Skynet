"""Fixed offline Chrome fixture. Never accepts arbitrary URLs, paths or instructions."""
from pathlib import Path
from contextlib import closing
from skynet_runtime.checkpoints import Checkpoints, InterruptedRun
import json
import time

from skynet_runtime.invoice_worker import HEADER, run_queue

PAGE = """<!doctype html><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'">
<title>Skynet · учебные счета</title>
<h1>Сверка счетов</h1>
<main></main>
<script>
for(const [id,total,csv] of __FIXTURES__){
  const section=document.createElement('section');
  section.id=id;
  const label=document.createElement('span');
  label.textContent=total;
  const link=document.createElement('a');
  link.textContent='Скачать таблицу';
  link.download=id+'.csv';
  link.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));
  const field=document.createElement('textarea');
  const save=document.createElement('button');
  save.textContent='Сохранить отчёт';
  const record=document.createElement('output');
  record.textContent=localStorage.getItem(id)||'';
  save.onclick=()=>{
    localStorage.setItem('attempts',String(Number(localStorage.getItem('attempts'))+1));
    if(record.textContent || !field.value) return;
    localStorage.setItem(id,field.value);
    record.textContent=field.value;
    field.disabled=save.disabled=true;
  };
  section.append(label,link,field,save,record);
  document.querySelector('main').append(section);
}
</script>"""


def run(call,element,folder:Path,workspace=None,interrupt=False,*,note=None):
    rows = [["case1","350",HEADER+"\nA1;шт;3;120;350"],
            ["case2","17","damaged"],
            ["case3","2,56",HEADER+"\nB2;кг;0,125;10,20;1,28\nB2;КГ;0,125;10,20;1,28"],
            ["case4","310",HEADER+"\nC3;м;2;150;300"]]
    page = (workspace or folder)/"desk.html"
    page.write_text(PAGE.replace("__FIXTURES__",json.dumps(rows)),encoding="utf-8")
    call("POST","/url",{"url":page.as_uri()})
    pending = call("POST","/execute/sync",{"script":"return Array.from(document.querySelectorAll('section'),s=>s.id)","args":[]})

    def download(key):
        total = call("GET",element("#"+key+" span")+"/text")
        path = folder/(key+".csv")
        if path.exists():
            path.unlink()
        call("POST",element("#"+key+" a")+"/click",{})
        for _ in range(100):
            if path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=65536:
                return path.read_bytes(),total
            time.sleep(.05)
        raise TimeoutError("Missing download")

    def readback(key):
        return call("GET",element("#"+key+" output")+"/property/textContent")

    def save(key,content):
        call("POST",element("#"+key+" textarea")+"/value",{"text":content})
        call("POST",element("#"+key+" button")+"/click",{})

        if interrupt:
            raise InterruptedRun()

    if workspace is not None:
        with closing(Checkpoints(workspace/"journal.db","invoice-v1")) as journal:
            if not interrupt and journal.totals()!={"pending":1}:
                raise RuntimeError("Expected one uncertain write")
            first = run_queue(pending,download,save,readback,journal=journal)
            if note is not None:
                note("repeat")
            second = run_queue(pending,download,save,readback,journal=journal)
            if journal.totals()!={"verified":3}:
                raise RuntimeError("Incomplete checkpoint recovery")
    else:
        first = run_queue(pending,download,save,readback)
        if note is not None:
            note("repeat")
        second = run_queue(pending,download,save,readback)
    attempts = call("POST","/execute/sync",{"script":"return Number(localStorage.getItem('attempts'))","args":[]})
    if attempts!=3:
        raise RuntimeError("Unexpected number of clicks")
    if readback("case2"):
        raise RuntimeError("Bad CSV was accepted")
    expected = {"case1":("matches",["math"]), "case3":("matches",["repeat","repeat"]),
                "case4":("mismatch",[])}
    for key,(total,flags) in expected.items():
        record = json.loads(readback(key).split(" ",1)[1])
        if record["total_status"]!=total or [flag for row in record["review"] for flag in row["flags"]]!=flags:
            raise RuntimeError("Unexpected browser report")
    return first,second
