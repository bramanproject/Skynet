import json
import urllib.error
import urllib.request


MAX_MODEL_RESPONSE_BYTES = 2 * 1024 * 1024


class BudgetExceeded(RuntimeError): pass
class ModelNotConfigured(RuntimeError): pass


class OpenAICompatibleClient:
    def __init__(self, settings, store): self.s=settings; self.store=store
    def complete(self, system, user):
        if not self.s.model_ready: raise ModelNotConfigured("Set OPENAI_API_KEY and OPENAI_MODEL in Railway Variables.")
        calls,spent=self.store.usage_today()
        if self.s.max_calls_per_day==0 or calls>=self.s.max_calls_per_day: raise BudgetExceeded("Daily model-call limit reached.")
        if self.s.daily_budget_usd<=0: raise BudgetExceeded("Model API is disabled: daily budget is zero.")
        if spent>=self.s.daily_budget_usd: raise BudgetExceeded("Daily estimated API budget reached.")
        body=json.dumps({"model":self.s.openai_model,"messages":[{"role":"system","content":system},{"role":"user","content":user}],"max_tokens":self.s.max_output_tokens,"temperature":0.2}).encode()
        req=urllib.request.Request(self.s.openai_base_url+"/chat/completions",data=body,headers={"Authorization":"Bearer "+self.s.openai_api_key,"Content-Type":"application/json"},method="POST")
        try:
            with urllib.request.urlopen(req,timeout=90) as r:
                raw = r.read(MAX_MODEL_RESPONSE_BYTES + 1)
                if len(raw) > MAX_MODEL_RESPONSE_BYTES:
                    raise RuntimeError("Model API response exceeded the 2 MiB safety limit.")
                data=json.loads(raw.decode())
        except urllib.error.HTTPError as e: raise RuntimeError(f"Model API HTTP {e.code}: {e.read(1000).decode('utf-8','replace')}") from e
        except (urllib.error.URLError,TimeoutError) as e: raise RuntimeError(f"Model API network error: {e}") from e
        choices=data.get("choices") or []
        if not choices: raise RuntimeError("Model API returned no choices.")
        u=data.get("usage") or {}; inp=int(u.get("prompt_tokens",0) or 0); out=int(u.get("completion_tokens",0) or 0)
        cost=inp*self.s.input_usd_per_1m/1_000_000+out*self.s.output_usd_per_1m/1_000_000
        self.store.add_usage(self.s.openai_model,inp,out,cost)
        return choices[0].get("message",{}).get("content","")
