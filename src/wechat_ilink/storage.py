from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .constants import FIXED_BASE_URL
from .models import Contact, LoginSession

APP_DIR_ENV = "WECHAT_ILINK_HOME"
LEGACY_APP_DIR_ENV = "WECHAT_CLI_HOME"


class FileStore:
    def __init__(self, root: str | Path | None = None) -> None:
        configured = root or os.environ.get(APP_DIR_ENV) or os.environ.get(LEGACY_APP_DIR_ENV)
        self.root = Path(configured).expanduser().resolve() if configured else Path.home() / ".wechat-ilink"

    @property
    def token_path(self) -> Path:
        return self.root / "session.json"

    @property
    def contacts_path(self) -> Path:
        return self.root / "contacts.json"

    @property
    def media_dir(self) -> Path:
        return self.root / "media"

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.media_dir.mkdir(parents=True, exist_ok=True)

    def load_session(self) -> LoginSession:
        data = _load_json(self.token_path, {})
        return LoginSession(
            bot_token=data.get("bot_token"),
            base_url=data.get("base_url") or FIXED_BASE_URL,
            bot_id=data.get("bot_id"),
            user_id=data.get("user_id"),
            sync_buf=data.get("sync_buf") or data.get("get_updates_buf", ""),
        )

    def save_session(self, session: LoginSession) -> None:
        self.ensure()
        _save_json(
            self.token_path,
            {
                "bot_token": session.bot_token,
                "base_url": session.base_url or FIXED_BASE_URL,
                "bot_id": session.bot_id,
                "user_id": session.user_id,
                "sync_buf": session.sync_buf,
            },
        )

    def clear_session(self) -> None:
        if self.token_path.exists():
            self.token_path.unlink()

    def load_contacts(self) -> dict[str, Contact]:
        raw = _load_json(self.contacts_path, {})
        contacts: dict[str, Contact] = {}
        for user_id, item in raw.items():
            if not isinstance(item, dict):
                continue
            contacts[user_id] = Contact(
                user_id=item.get("user_id") or user_id,
                name=item.get("name") or _fallback_name(user_id),
                context_token=item.get("context_token", ""),
                last_seen=int(item.get("last_seen") or 0),
            )
        return contacts

    def save_contacts(self, contacts: dict[str, Contact]) -> None:
        self.ensure()
        _save_json(
            self.contacts_path,
            {
                user_id: {
                    "user_id": contact.user_id,
                    "name": contact.name,
                    "context_token": contact.context_token,
                    "last_seen": contact.last_seen,
                }
                for user_id, contact in contacts.items()
            },
        )


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _fallback_name(user_id: str) -> str:
    if user_id.startswith("o9") and len(user_id) > 15:
        return f"{user_id[:6]}***{user_id[-4:]}"
    return user_id.split("@", 1)[0]
