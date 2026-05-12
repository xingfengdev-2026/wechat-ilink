from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from .constants import (
    ITEM_TYPE_FILE,
    ITEM_TYPE_IMAGE,
    ITEM_TYPE_TEXT,
    ITEM_TYPE_VIDEO,
    ITEM_TYPE_VOICE,
    MESSAGE_TYPE_USER,
)


class MediaKind(str, Enum):
    IMAGE = "image"
    VOICE = "voice"
    FILE = "file"
    VIDEO = "video"


@dataclass(slots=True)
class LoginSession:
    bot_token: str | None = None
    base_url: str = ""
    bot_id: str | None = None
    user_id: str | None = None
    sync_buf: str = ""

    @property
    def logged_in(self) -> bool:
        return bool(self.bot_token)


@dataclass(slots=True)
class Contact:
    user_id: str
    name: str
    context_token: str = ""
    last_seen: int = 0


@dataclass(slots=True)
class UploadedMedia:
    filekey: str
    download_param: str
    aes_key_hex: str
    plaintext_size: int
    ciphertext_size: int
    kind: MediaKind
    file_name: str = ""

    @property
    def aes_key_for_message(self) -> str:
        return self.aes_key_hex


@dataclass(slots=True)
class MediaAttachment:
    kind: MediaKind
    file_name: str = ""
    encrypted_query_param: str = ""
    aes_key: str = ""
    size: int | None = None
    local_path: Path | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class MessageItem:
    type: int
    text: str = ""
    attachment: MediaAttachment | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class Message:
    message_type: int
    from_user_id: str
    to_user_id: str
    context_token: str
    msg_id: str
    text: str
    items: list[MessageItem]
    raw: dict[str, Any]

    @property
    def is_inbound(self) -> bool:
        return self.message_type == MESSAGE_TYPE_USER

    @property
    def media(self) -> list[MediaAttachment]:
        return [item.attachment for item in self.items if item.attachment is not None]


def item_type_name(item_type: int) -> str:
    return {
        ITEM_TYPE_TEXT: "text",
        ITEM_TYPE_IMAGE: "image",
        ITEM_TYPE_VOICE: "voice",
        ITEM_TYPE_FILE: "file",
        ITEM_TYPE_VIDEO: "video",
    }.get(item_type, f"unknown:{item_type}")
