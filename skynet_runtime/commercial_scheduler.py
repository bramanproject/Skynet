"""Bounded, opt-in daily commercial review scheduler."""
import hashlib
from datetime import timezone
from urllib.parse import urlsplit

from .safe_fetch_tool import SafeFetchTool


def schedule_commercial_reviews(store, settings, now):
    if now.tzinfo is None:
        raise ValueError("Scheduler requires timezone-aware time.")
    now = now.astimezone(timezone.utc)
    if (getattr(settings, "cached_digest", False) or now.hour < settings.daily_hour_utc or not settings.model_ready
            or settings.daily_budget_usd <= 0 or settings.monthly_budget_usd <= 0 or settings.max_calls_per_day <= 0
            or settings.input_usd_per_1m <= 0 or settings.output_usd_per_1m <= 0
            or store.is_paused()):
        return []
    tool = SafeFetchTool(settings)
    result = []
    for url in settings.commercial_sources[:3]:
        try:
            tool.validate_request(url)
            parsed = urlsplit(url)
            if parsed.query or parsed.fragment:
                raise ValueError("Scheduled sources must not contain queries or fragments.")
        except (ValueError, RuntimeError):
            continue
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]
        day = now.date().isoformat()
        job_id = store.enqueue("opportunity_review", {"url": url, "date": day, "scheduled": True},
                               lane="revenue", priority=100,
                               idempotency_key=f"commercial:{day}:{digest}")
        result.append(job_id)
    return result
