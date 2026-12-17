"""OpenAI-compatible model router with bounded escalation and tool loop."""
from __future__ import annotations
import json, os, time, calendar, urllib.request, urllib.error

TOOLS = [
 {"type":"function","function":{"name":"list_files","description":"List project files under the workspace.","parameters":{"type":"object","properties":{"path":{"type":"string","default":"."}},"required":[]}}},
 {"type":"function","function":{"name":"read_file","description":"Read a UTF-8 project file. Never read secrets or files outside workspace.","parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}},
 {"type":"function","function":{"name":"write_file","description":"Create or replace a project text file. Only source/docs/tests; protected files and secrets are denied.","parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"]}}},
 {"type":"function","function":{"name":"run_tests","description":"Run the fixed Python unittest suite. No arbitrary shell commands are allowed.","parameters":{"type":"object","properties":{},"required":[]}}},
 {"type":"function","function":{"name":"web_search","description":"Search the live public web for current information. Return source URLs, dates and snippets; prefer official sources.","parameters":{"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}}},
 {"type":"function","function":{"name":"web_fetch","description":"Fetch a public web page as readable Markdown. Use a URL from search results or an official documentation URL.","parameters":{"type":"object","properties":{"url":{"type":"string"}},"required":["url"]}}},
 {"type":"function","function":{"name":"fetch_url","description":"Fetch a public HTTPS documentation page from the local hostname allowlist.","parameters":{"type":"object","properties":{"url":{"type":"string"}},"required":["url"]}}}
]

class ModelRouter:
    def __init__(self):
        self.primary_key=os.getenv('PRIMARY_API_KEY','')
        self.primary_base=os.getenv('PRIMARY_BASE_URL','https://api.deepseek.com')
        self.primary_model=os.getenv('PRIMARY_MODEL','deepseek-flash')
        self.escalation_key=os.getenv('ESCALATION_API_KEY','')
        self.escalation_base=os.getenv('ESCALATION_BASE_URL','https://api.openai.com/v1')
        self.escalation_model=os.getenv('ESCALATION_MODEL','gpt-6.3-astra')
        self.max_escalations=int(os.getenv('MAX_ESCALATIONS_PER_TASK','1'))
        self.max_tool_calls=int(os.getenv('MAX_TOOL_CALLS_PER_TASK','8'))
        self.calls=0
        self.max_monthly_spend=float(os.getenv('MAX_MONTHLY_SPEND_USD','0'))
        self.max_output_tokens=int(os.getenv('MAX_OUTPUT_TOKENS','4096'))
        self.primary_input_rate=float(os.getenv('PRIMARY_INPUT_USD_PER_MILLION','0.15'))
        self.primary_output_rate=float(os.getenv('PRIMARY_OUTPUT_USD_PER_MILLION','0.60'))
        self.escalation_input_rate=float(os.getenv('ESCALATION_INPUT_USD_PER_MILLION','8.00'))
        self.escalation_output_rate=float(os.getenv('ESCALATION_OUTPUT_USD_PER_MILLION','40.00'))
        self.store=None

    def _request(self, base, key, model, messages, tools=None, provider='primary'):
        if not key: raise RuntimeError('API key is not configured for selected model provider')
        body={"model":model,"messages":messages,"temperature":0.2,"max_tokens":self.max_output_tokens}
        in_rate=self.escalation_input_rate if provider=='escalation' else self.primary_input_rate
        out_rate=self.escalation_output_rate if provider=='escalation' else self.primary_output_rate
        estimate_input=max(1,sum(len(json.dumps(m,ensure_ascii=False)) for m in messages)//4)
        reserve=(estimate_input*in_rate+self.max_output_tokens*out_rate)/1_000_000
        if self.store:
            now=time.gmtime(); month_start=calendar.timegm((now.tm_year,now.tm_mon,1,0,0,0))
            if self.store.spend_since(month_start)+reserve>self.max_monthly_spend:
                raise RuntimeError(f'Monthly model budget cap reached or too low: cap=${self.max_monthly_spend:.2f}, reserved estimate=${reserve:.4f}. Increase MAX_MONTHLY_SPEND_USD only after owner approval.')
        if tools: body.update({"tools":tools,"tool_choice":"auto"})
        req=urllib.request.Request(base.rstrip('/')+'/chat/completions',
             data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},method='POST')
        try:
            with urllib.request.urlopen(req,timeout=90) as res: data=json.loads(res.read().decode())
        except urllib.error.HTTPError as e:
            detail=e.read().decode(errors='replace')[:1200]
            raise RuntimeError(f'Model API HTTP {e.code}: {detail}') from e
        usage=data.get('usage') or {}
        input_tokens=int(usage.get('prompt_tokens',estimate_input))
        output_tokens=int(usage.get('completion_tokens',0))
        cost=(input_tokens*in_rate+output_tokens*out_rate)/1_000_000
        if self.store: self.store.add_usage(provider,model,input_tokens,output_tokens,cost)
        return data['choices'][0]['message']

    def run(self, prompt, tool_runner, workspace_summary='', store=None):
        self.store=store
        messages=[{"role":"system","content":(
          "You are Skynet, an autonomous but cautious software/research operator. "
          "Work only inside the supplied project workspace. Use tools to inspect, edit and test. "
          "Never request, expose, read or write secrets. Never make purchases, publish, message customers, "
          "submit bids, sign contracts, or perform irreversible external actions. "
          "Prefer small verified changes. Run tests after code edits. Report facts, uncertainty and blockers. "
          "If you cannot verify a claim, say so. If the task requires reasoning beyond your reliable ability, or you have failed twice, end your answer with [[ESCALATE_TO_STRONG_MODEL]] so a stronger model independently reviews it. Workspace context: "+workspace_summary)},
          {"role":"user","content":prompt}]
        provider='primary'; escalations=0; tool_calls=0
        while True:
            if provider=='primary': msg=self._request(self.primary_base,self.primary_key,self.primary_model,messages,TOOLS,provider='primary')
            else: msg=self._request(self.escalation_base,self.escalation_key,self.escalation_model,messages,TOOLS,provider='escalation')
            messages.append(msg)
            calls=msg.get('tool_calls') or []
            if not calls:
                content=msg.get('content') or ''
                # Explicit escalation marker lets the inexpensive model defer hard reasoning.
                if '[[ESCALATE_TO_STRONG_MODEL]]' in content and escalations < self.max_escalations and self.escalation_key:
                    escalations+=1; provider='escalation'
                    messages.append({"role":"user","content":"Review the previous work independently, resolve the hard issue, and provide a verified answer. Do not repeat unsupported claims."})
                    continue
                return content
            for call in calls:
                tool_calls+=1
                if tool_calls>self.max_tool_calls: return 'Stopped: per-task tool-call limit reached. Partial trace is in task events.'
                fn=call['function']; args=json.loads(fn.get('arguments') or '{}')
                try: result=tool_runner(fn['name'],args)
                except Exception as e: result={"error":str(e)}
                messages.append({"role":"tool","tool_call_id":call['id'],"content":json.dumps(result,ensure_ascii=False)[:12000]})
