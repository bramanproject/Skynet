import json
import urllib.error
import urllib.request

MAX_MODEL_RESPONSE_BYTES = 2 * 1024 * 1024


class BudgetExceeded(RuntimeError):
    pass


class ModelNotConfigured(RuntimeError):
    pass


class OpenAICompatibleClient:
    def __init__(self, settings, store, *, trial=None):
        self.trial = trial
        self.s = settings
        self.store = store

    def complete(self, system, user):
        message = self.complete_messages(
            system, [{"role": "user", "content": user}]
        )
        return message.get("content") or ""

    def complete_messages(self, system, messages, tools=None):
        """Send one guarded chat-completions request and return its assistant message."""
        if not self.s.model_ready:
            raise ModelNotConfigured("Set OPENAI_API_KEY and OPENAI_MODEL in Railway Variables.")
        if self.s.input_usd_per_1m <= 0 or self.s.output_usd_per_1m <= 0:
            raise BudgetExceeded("Model pricing must be configured with positive input and output rates.")
        if self.s.max_calls_per_day <= 0 or self.s.daily_budget_usd <= 0 or self.s.monthly_budget_usd <= 0:
            raise BudgetExceeded("Model API is disabled by the daily call or budget limit.")

        request_data = {
            "model": self.s.openai_model,
            "messages": [{"role": "system", "content": system}] + messages,
            "max_tokens": self.s.max_output_tokens,
            "temperature": 0.2,
        }
        if (getattr(self.s,"probe_model",False) and self.s.openai_base_url=="https://api.deepseek.com"
                and self.s.openai_model=="deepseek-flash" and not tools):
            request_data["thinking"] = {"type":"disabled"}
        if tools:
            request_data["tools"] = tools
            request_data["tool_choice"] = "auto"

        # Reserve against the complete serialized request, including tool schemas
        # and prior tool results, before any provider network I/O.
        input_bytes = len(json.dumps(request_data, ensure_ascii=False).encode("utf-8"))
        estimated_input_tokens = input_bytes
        estimated_cost = (
            estimated_input_tokens * self.s.input_usd_per_1m
            + self.s.max_output_tokens * self.s.output_usd_per_1m
        ) / 1_000_000
        if self.trial:
            estimated_cost += 1024*self.s.input_usd_per_1m/1_000_000
        reservation = self.store.reserve_usage(
            estimated_cost, self.s.max_calls_per_day, self.s.daily_budget_usd, self.s.monthly_budget_usd,
            **({"trial":self.trial} if self.trial else {})
        )
        if reservation is None:
            raise BudgetExceeded("Daily/monthly model-call or estimated spend limit reached; request was not sent.")

        completed = False
        dispatched = False
        try:
            body = json.dumps(request_data, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                self.s.openai_base_url + "/chat/completions",
                data=body,
                headers={
                    "Authorization": "Bearer " + self.s.openai_api_key,
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                dispatched = True
                with urllib.request.urlopen(req, timeout=90) as response:
                    raw = response.read(MAX_MODEL_RESPONSE_BYTES + 1)
                    if len(raw) > MAX_MODEL_RESPONSE_BYTES:
                        raise RuntimeError("Model API response exceeded the 2 MiB safety limit.")
                    data = json.loads(raw.decode("utf-8"))
            except urllib.error.HTTPError as exc:
                raise RuntimeError(f"Model API HTTP {exc.code}") from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                raise RuntimeError(f"Model API network error: {exc}") from exc

            choices = data.get("choices") or []
            if not choices or not isinstance(choices[0].get("message"), dict):
                raise RuntimeError("Model API returned no valid assistant message.")
            usage = data.get("usage") or {}
            input_tokens = usage.get("prompt_tokens") if isinstance(usage, dict) else None
            output_tokens = usage.get("completion_tokens") if isinstance(usage, dict) else None
            known_usage = all(type(v) is int and v >= 0 for v in (input_tokens, output_tokens))
            if known_usage:
                actual_cost = (
                    input_tokens * self.s.input_usd_per_1m
                    + output_tokens * self.s.output_usd_per_1m
                ) / 1_000_000
            else:
                # Missing provider usage must not turn a paid call into $0 usage.
                input_tokens = estimated_input_tokens
                output_tokens = self.s.max_output_tokens
                actual_cost = estimated_cost
            self.store.complete_usage_reservation(
                reservation, self.s.openai_model, input_tokens, output_tokens, actual_cost, uncertain=not known_usage
            )
            completed = True
            return choices[0]["message"]
        finally:
            if not completed:
                if dispatched:
                    # A failed response does not prove that inference was free.
                    # Keep the conservative estimate counted until billing reconciliation.
                    self.store.complete_usage_reservation(reservation, self.s.openai_model,
                        estimated_input_tokens, self.s.max_output_tokens, estimated_cost, uncertain=True)
                else:
                    self.store.release_usage_reservation(reservation)
