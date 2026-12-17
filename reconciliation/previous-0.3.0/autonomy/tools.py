"""Narrow tool allowlist. No arbitrary shell, network writes, or secret access."""
from __future__ import annotations
import ipaddress, json, os, socket, subprocess, sys, urllib.parse, urllib.request, urllib.error
from pathlib import Path

BLOCKED_NAMES={'.env','.env.local','.env.production','id_rsa','id_ed25519','credentials.json','secrets.json'}
ALLOWED_FETCH_HOSTS={x.strip().lower() for x in os.getenv('FETCH_ALLOWED_HOSTS','').split(',') if x.strip()}

class ToolRunner:
    def __init__(self, workspace, store=None):
        self.root=Path(workspace).resolve(); self.store=store
        self.deepseek_key=os.getenv('DEEPSEEK_API_KEY') or os.getenv('PRIMARY_API_KEY','')
        self.monthly_cap=float(os.getenv('MAX_MONTHLY_SPEND_USD','0'))
    def _deepseek_tool(self, endpoint, payload):
        if not self.deepseek_key: raise RuntimeError('DEEPSEEK_API_KEY (or PRIMARY_API_KEY) is required for server-side web search/fetch')
        if self.store:
            import calendar, time
            now=time.gmtime(); start=calendar.timegm((now.tm_year,now.tm_mon,1,0,0,0))
            if self.store.spend_since(start)+0.00075>self.monthly_cap:
                raise RuntimeError('Monthly spend cap reached: web search/fetch requires a $0.00075 reservation')
        req=urllib.request.Request('https://api.deepseek.com/v1/tools/'+endpoint,
            data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+self.deepseek_key,'Content-Type':'application/json'},method='POST')
        try:
            with urllib.request.urlopen(req,timeout=45) as r: data=json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            raise RuntimeError(f'DeepSeek {endpoint} HTTP {e.code}: '+e.read().decode(errors='replace')[:800]) from e
        billable=bool(data.get('results')) if endpoint=='search' else bool(data.get('content'))
        if self.store and billable: self.store.add_usage('deepseek-search-fetch',endpoint,0,0,0.00075)
        return data
    def safe_path(self, rel):
        p=(self.root/rel).resolve()
        if p!=self.root and self.root not in p.parents: raise ValueError('Path escapes workspace')
        if p.name.lower() in BLOCKED_NAMES or any(x.startswith('.env') for x in p.parts): raise ValueError('Protected secret path')
        return p
    def __call__(self,name,args):
        if name=='list_files':
            p=self.safe_path(args.get('path','.'))
            return {"files":[str(x.relative_to(self.root)) for x in sorted(p.rglob('*')) if x.is_file() and len(x.relative_to(self.root).parts)<5][:250]}
        if name=='read_file':
            p=self.safe_path(args['path'])
            if p.stat().st_size>200000: raise ValueError('File exceeds 200 KB read limit')
            return {"content":p.read_text(encoding='utf-8')}
        if name=='write_file':
            p=self.safe_path(args['path'])
            if p.suffix.lower() not in {'.py','.md','.txt','.toml','.yaml','.yml','.json','.csv','.html','.css','.js'}: raise ValueError('File extension not allowed')
            if len(args['content'].encode())>150000: raise ValueError('File exceeds 150 KB write limit')
            p.parent.mkdir(parents=True,exist_ok=True); p.write_text(args['content'],encoding='utf-8')
            return {"written":str(p.relative_to(self.root)),"bytes":p.stat().st_size}
        if name=='run_tests':
            proc=subprocess.run([sys.executable,'-B','-m','unittest','discover','-v'],cwd=self.root,capture_output=True,text=True,timeout=120)
            return {"exit_code":proc.returncode,"stdout":proc.stdout[-10000:],"stderr":proc.stderr[-10000:]}
        if name=='web_search':
            q=str(args['query']).strip()
            if not q or len(q)>128: raise ValueError('Search query must contain 1-128 characters')
            return self._deepseek_tool('search',{'query':q,'count':5,'need_content':True})
        if name=='web_fetch':
            u=urllib.parse.urlparse(args['url'])
            if u.scheme not in {'http','https'} or not u.hostname or u.username or u.password: raise ValueError('Only public HTTP(S) URLs without credentials are allowed')
            return self._deepseek_tool('fetch',{'url':args['url']})
        if name=='fetch_url':
            u=urllib.parse.urlparse(args['url'])
            if u.scheme!='https' or not u.hostname or u.hostname.lower() not in ALLOWED_FETCH_HOSTS: raise ValueError('URL host is not on FETCH_ALLOWED_HOSTS allowlist')
            for info in socket.getaddrinfo(u.hostname,443,type=socket.SOCK_STREAM):
                ip=ipaddress.ip_address(info[4][0])
                if not ip.is_global: raise ValueError('Non-public network address denied')
            req=urllib.request.Request(args['url'],headers={'User-Agent':'SkynetResearchBot/0.1'})
            with urllib.request.urlopen(req,timeout=20) as r:
                raw=r.read(500000)
                return {"status":r.status,"content_type":r.headers.get('Content-Type'),"text":raw.decode('utf-8',errors='replace')[:30000]}
        raise ValueError('Tool not allowed: '+name)
