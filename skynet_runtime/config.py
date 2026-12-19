from dataclasses import dataclass, field
import os
import math


def _int(name, default, low, high):
    try: value = int(os.getenv(name, str(default)))
    except ValueError: value = default
    return max(low, min(high, value))


def _float(name, default, low=0.0):
    try: value = float(os.getenv(name, str(default)))
    except ValueError: value = default
    return max(low, value) if math.isfinite(value) else default


@dataclass(frozen=True)
class Settings:
    openai_api_key: str = field(repr=False)
    openai_base_url: str
    openai_model: str
    daily_budget_usd: float
    input_usd_per_1m: float
    output_usd_per_1m: float
    max_output_tokens: int
    max_calls_per_day: int
    telegram_bot_token: str
    telegram_allowed_user_ids: frozenset
    daily_hour_utc: int
    db_path: str
    log_level: str
    fetch_allowed_hosts: frozenset
    commercial_sources: tuple = ()
    monthly_budget_usd: float = 0.0
    evidence_sources: tuple = ()
    cached_digest: bool = False
    deepseek_key: str = field(default="", repr=False)

    community_feeds: bool = False
    project_feed: bool = False
    extra_feeds: tuple = ()
    probe_model: bool = False
    probe_daily: float = 0
    probe_monthly: float = 0
    probe_calls: int = 0
    probe_until: str = ""
    director_trial: bool = False

    @classmethod
    def from_env(cls):
        ids = {int(x.strip()) for x in os.getenv("TELEGRAM_ALLOWED_USER_IDS", "").split(",") if x.strip().isascii() and x.strip().isdigit() and int(x.strip()) > 0}
        hosts = {x.strip().encode("idna").decode("ascii").lower().rstrip(".") for x in os.getenv("SKYNET_FETCH_ALLOWED_HOSTS", "").split(",") if x.strip()}
        return cls(os.getenv("OPENAI_API_KEY", "").strip(), os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
                   os.getenv("OPENAI_MODEL", "").strip(), _float("OPENAI_DAILY_BUDGET_USD", 0),
                   _float("OPENAI_INPUT_USD_PER_1M", 0), _float("OPENAI_OUTPUT_USD_PER_1M", 0),
                   _int("OPENAI_MAX_OUTPUT_TOKENS", 1200, 100, 8000), _int("OPENAI_MAX_CALLS_PER_DAY", 8, 0, 1000),
                   os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), frozenset(ids), _int("SKYNET_DAILY_HOUR_UTC", 9, 0, 23),
                   os.getenv("SKYNET_DB_PATH", "/data/skynet.sqlite3"), os.getenv("SKYNET_LOG_LEVEL", "INFO").upper(),
                   frozenset(hosts), tuple(dict.fromkeys(x.strip() for x in os.getenv("SKYNET_COMMERCIAL_SOURCES", "").splitlines() if x.strip()))[:3], _float("OPENAI_MONTHLY_BUDGET_USD", 0),
                   tuple(dict.fromkeys(x.strip() for x in os.getenv("SKYNET_EVIDENCE_SOURCES", "").splitlines() if x.strip()))[:5],
                   os.getenv("SKYNET_CACHED_DIGEST", "0").strip() == "1", os.getenv("DEEPSEEK_API_KEY","").strip(),
                   os.getenv("SKYNET_COMMUNITY_FEEDS","0").strip()=="1",
                   os.getenv("SKYNET_PROJECT_FEED","0").strip()=="1",
                   tuple(key for key in ("wl","dev","contract","him") if key in os.getenv("SKYNET_EXTRA_PROJECT_FEEDS","").split(","))
                   + (("wwr",) if os.getenv("SKYNET_WWR_FEED","0").strip()=="1" else ()),
                   probe_model=os.getenv("SKYNET_PROBE_MODEL","0").strip()=="1",
                   probe_daily=_float("SKYNET_PROBE_DAILY_USD",0),
                   probe_monthly=_float("SKYNET_PROBE_MONTHLY_USD",0),
                   probe_calls=_int("SKYNET_PROBE_CALLS_PER_DAY",0,0,1000),
                   probe_until=os.getenv("SKYNET_PROBE_UNTIL_UTC","").strip(),
                   director_trial=os.getenv("SKYNET_DIRECTOR_TRIAL","").strip()=="1")

    @property
    def model_ready(self): return bool(self.openai_api_key and self.openai_model)

    @property
    def funded_model_ready(self):
        return (self.model_ready and self.daily_budget_usd > 0 and self.monthly_budget_usd > 0
                and self.max_calls_per_day > 0 and self.input_usd_per_1m > 0
                and self.output_usd_per_1m > 0)

    @property
    def telegram_ready(self): return bool(self.telegram_bot_token and self.telegram_allowed_user_ids)
