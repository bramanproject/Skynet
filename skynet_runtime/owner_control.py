"""Internal owner control service; adapters must authenticate before calling."""
class OwnerControl:
    def __init__(self, store, allowed_owner_ids):
        self.store = store
        self.allowed_owner_ids = frozenset(allowed_owner_ids)

    def _check_owner(self, owner_id):
        if type(owner_id) is not int or owner_id <= 0 or owner_id not in self.allowed_owner_ids:
            raise PermissionError("Owner not authorized.")

    def submit_message(self, owner_id, text, *, channel, request_id, telegram_chat_id=None):
        self._check_owner(owner_id)
        if channel not in {"telegram", "web", "desktop", "mobile"}:
            raise ValueError("Unknown owner channel.")
        if not isinstance(text, str) or not text.strip() or len(text) > 12000:
            raise ValueError("Message must contain 1 to 12000 characters.")
        if not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 120:
            raise ValueError("Invalid request identifier.")
        payload = {"text": text, "telegram_user_id": owner_id, "channel": channel}
        if channel == "telegram":
            if telegram_chat_id != owner_id or not request_id.isascii() or not request_id.isdigit():
                raise PermissionError("Invalid private Telegram message.")
            payload.update(telegram_chat_id=telegram_chat_id, telegram_message_id=int(request_id))
            key = f"telegram:{owner_id}:{request_id}"
        else:
            if telegram_chat_id is not None:
                raise ValueError("Telegram destination is not valid for this channel.")
            key = f"owner:{channel}:{owner_id}:{request_id}"
        return self.store.enqueue("owner_prompt", payload, lane="core", priority=10, idempotency_key=key)

    def get_result(self, owner_id, job_id):
        self._check_owner(owner_id)
        return self.store.get_owner_job(job_id, owner_id)
