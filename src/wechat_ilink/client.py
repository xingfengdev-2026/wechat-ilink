from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Callable, Iterator

import requests

from .api import ILinkAPI, normalize_bot_id
from .constants import (
    CDN_BASE_URL,
    DEFAULT_LOGIN_TIMEOUT_SECONDS,
    DEFAULT_LONG_POLL_SECONDS,
    ITEM_TYPE_TEXT,
    MESSAGE_STATE_FINISH,
    MESSAGE_TYPE_BOT,
    MESSAGE_TYPE_USER,
)
from .exceptions import ILinkAuthError, ILinkNotLoggedIn
from .media import (
    build_media_message_item,
    download_attachment,
    extract_attachment,
    guess_media_kind,
    upload_media,
)
from .models import Contact, LoginSession, MediaAttachment, MediaKind, Message, MessageItem, UploadedMedia
from .qr import save_qr_image
from .storage import FileStore


StatusCallback = Callable[[str, dict[str, Any]], None]
QRCodeCallback = Callable[[dict[str, Any]], None]


class WeChatClient:
    """High-level SDK for WeChat iLink Bot messaging."""

    def __init__(
        self,
        *,
        store: FileStore | None = None,
        session: LoginSession | None = None,
        api: ILinkAPI | None = None,
        cdn_base_url: str = CDN_BASE_URL,
    ) -> None:
        self.store = store or FileStore()
        self.session = session or self.store.load_session()
        if self.session.bot_token and not self.session.bot_id:
            self.session.bot_id = normalize_bot_id(self.session.bot_token)
        self.api = api or ILinkAPI(self.session)
        self.cdn_base_url = cdn_base_url
        self.contacts: dict[str, Contact] = self.store.load_contacts()

    @property
    def logged_in(self) -> bool:
        return self.session.logged_in

    def login(
        self,
        *,
        on_qrcode: QRCodeCallback | None = None,
        on_status: StatusCallback | None = None,
        timeout: int = DEFAULT_LOGIN_TIMEOUT_SECONDS,
        bot_type: str = "3",
    ) -> LoginSession:
        started_at = time.monotonic()
        qr_data = self.api.get_qrcode(bot_type=bot_type)
        if on_qrcode:
            on_qrcode(qr_data)
        qrcode = qr_data.get("qrcode")
        if not qrcode:
            raise RuntimeError(f"iLink did not return a qrcode: {qr_data}")

        last_status = ""
        while time.monotonic() - started_at < timeout:
            data = self.api.poll_qrcode_status(qrcode)
            status = data.get("status", "")
            if status != last_status and on_status:
                on_status(status, data)
            last_status = status
            if status == "confirmed":
                self.store.save_session(self.session)
                return self.session
            if status == "expired":
                raise TimeoutError("The login QR code expired.")
            time.sleep(1)
        raise TimeoutError("Timed out while waiting for QR login confirmation.")

    def save_qrcode_image(self, qr_data: dict[str, Any], path: str | Path) -> Path:
        return save_qr_image(qr_data, path)

    def logout(self) -> None:
        self.session.bot_token = None
        self.session.bot_id = None
        self.session.user_id = None
        self.session.sync_buf = ""
        self.store.clear_session()

    def poll_once(self, *, timeout: int = DEFAULT_LONG_POLL_SECONDS, download_media: bool = False) -> list[Message]:
        if not self.logged_in:
            raise ILinkNotLoggedIn("Not logged in. Run `wechat-ilink login` first.")
        try:
            data = self.api.get_updates(timeout=timeout)
        except requests.exceptions.Timeout:
            return []
        except ILinkAuthError:
            self.logout()
            raise

        sync_buf = data.get("get_updates_buf")
        if sync_buf:
            self.session.sync_buf = sync_buf
            self.store.save_session(self.session)

        messages = [self.parse_message(raw) for raw in data.get("msgs") or []]
        inbound = [message for message in messages if message.is_inbound]
        for message in inbound:
            self._remember_contact(message)
            if download_media:
                for attachment in message.media:
                    self.download_attachment(attachment)
        if inbound:
            self.store.save_contacts(self.contacts)
        return messages

    def listen(
        self,
        *,
        timeout: int = DEFAULT_LONG_POLL_SECONDS,
        download_media: bool = False,
        stop_after: int | None = None,
    ) -> Iterator[Message]:
        seen = 0
        while True:
            for message in self.poll_once(timeout=timeout, download_media=download_media):
                yield message
                seen += 1
                if stop_after is not None and seen >= stop_after:
                    return

    def send_text(self, to: str, text: str, *, context_token: str | None = None) -> dict[str, Any]:
        contact = self.resolve_contact(to)
        token = context_token if context_token is not None else contact.context_token
        return self.api.send_message(self._message_payload(contact.user_id, [{"type": ITEM_TYPE_TEXT, "text_item": {"text": text}}], token))

    def send_media(
        self,
        to: str,
        path: str | Path,
        *,
        kind: MediaKind | str | None = None,
        caption: str = "",
        context_token: str | None = None,
    ) -> UploadedMedia:
        contact = self.resolve_contact(to)
        resolved_kind = MediaKind(kind) if isinstance(kind, str) else kind
        if resolved_kind is None:
            resolved_kind = guess_media_kind(path)
        uploaded = upload_media(
            self.api,
            path,
            to_user_id=contact.user_id,
            kind=resolved_kind,
            cdn_base_url=self.cdn_base_url,
        )
        token = context_token if context_token is not None else contact.context_token
        if caption:
            self.api.send_message(self._message_payload(contact.user_id, [{"type": ITEM_TYPE_TEXT, "text_item": {"text": caption}}], token))
        self.api.send_message(self._message_payload(contact.user_id, [build_media_message_item(uploaded)], token))
        return uploaded

    def send_image(self, to: str, path: str | Path, *, caption: str = "") -> UploadedMedia:
        return self.send_media(to, path, kind=MediaKind.IMAGE, caption=caption)

    def send_video(self, to: str, path: str | Path, *, caption: str = "") -> UploadedMedia:
        return self.send_media(to, path, kind=MediaKind.VIDEO, caption=caption)

    def send_file(self, to: str, path: str | Path, *, caption: str = "") -> UploadedMedia:
        return self.send_media(to, path, kind=MediaKind.FILE, caption=caption)

    def send_voice(self, to: str, path: str | Path, *, caption: str = "") -> UploadedMedia:
        return self.send_media(to, path, kind=MediaKind.VOICE, caption=caption)

    def send_typing(self, to: str, *, status: int = 1) -> dict[str, Any]:
        contact = self.resolve_contact(to)
        config = self.api.get_config(contact.user_id, contact.context_token)
        ticket = config.get("typing_ticket", "")
        return self.api.send_typing(contact.user_id, ticket, status=status)

    def download_attachment(self, attachment: MediaAttachment, *, output_dir: str | Path | None = None) -> Path:
        return download_attachment(
            attachment,
            output_dir=output_dir or self.store.media_dir,
            cdn_base_url=self.cdn_base_url,
            http=self.api.http,
        )

    def resolve_contact(self, name_or_id: str) -> Contact:
        if name_or_id in self.contacts:
            return self.contacts[name_or_id]
        if "@" in name_or_id:
            return Contact(user_id=name_or_id, name=name_or_id)
        needle = name_or_id.lower()
        matches = [contact for contact in self.contacts.values() if needle in contact.name.lower()]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            names = ", ".join(contact.name for contact in matches)
            raise RuntimeError(f"Contact name is ambiguous: {name_or_id}. Matches: {names}")
        raise RuntimeError("Contact not found. Ask the peer to message the bot first, then run `wechat-ilink listen`.")

    def list_contacts(self) -> list[Contact]:
        return sorted(self.contacts.values(), key=lambda contact: contact.last_seen, reverse=True)

    def parse_message(self, raw: dict[str, Any]) -> Message:
        items: list[MessageItem] = []
        text_parts: list[str] = []
        for raw_item in raw.get("item_list") or []:
            item_type = int(raw_item.get("type") or 0)
            if item_type == ITEM_TYPE_TEXT:
                text = raw_item.get("text_item", {}).get("text", "")
                if text:
                    text_parts.append(text)
                items.append(MessageItem(type=item_type, text=text, raw=raw_item))
                continue

            attachment = extract_attachment(raw_item)
            label = _attachment_label(attachment)
            if label:
                text_parts.append(label)
            items.append(MessageItem(type=item_type, text=label, attachment=attachment, raw=raw_item))

        return Message(
            message_type=int(raw.get("message_type") or 0),
            from_user_id=raw.get("from_user_id", ""),
            to_user_id=raw.get("to_user_id", ""),
            context_token=raw.get("context_token", ""),
            msg_id=str(raw.get("msg_id") or raw.get("message_id") or raw.get("client_id") or ""),
            text=" ".join(part for part in text_parts if part) or "[empty message]",
            items=items,
            raw=raw,
        )

    def _remember_contact(self, message: Message) -> None:
        if not message.from_user_id or message.message_type != MESSAGE_TYPE_USER:
            return
        display_name = (
            message.raw.get("from_user_nickname")
            or message.raw.get("from_user_name")
            or self.contacts.get(
                message.from_user_id,
                Contact(message.from_user_id, _fallback_name(message.from_user_id)),
            ).name
        )
        existing = self.contacts.get(message.from_user_id)
        self.contacts[message.from_user_id] = Contact(
            user_id=message.from_user_id,
            name=display_name,
            context_token=message.context_token or (existing.context_token if existing else ""),
            last_seen=int(time.time()),
        )

    def _message_payload(self, to_user_id: str, items: list[dict[str, Any]], context_token: str = "") -> dict[str, Any]:
        return {
            "msg": {
                "from_user_id": "",
                "to_user_id": to_user_id,
                "client_id": f"wechat-ilink:{int(time.time() * 1000)}-{os.urandom(4).hex()}",
                "message_type": MESSAGE_TYPE_BOT,
                "message_state": MESSAGE_STATE_FINISH,
                "context_token": context_token,
                "item_list": items,
            }
        }


def _attachment_label(attachment: MediaAttachment | None) -> str:
    if attachment is None:
        return "[media]"
    if attachment.kind == MediaKind.FILE:
        return f"[file: {attachment.file_name}]"
    return f"[{attachment.kind.value}]"


def _fallback_name(user_id: str) -> str:
    if user_id.startswith("o9") and len(user_id) > 15:
        return f"{user_id[:6]}***{user_id[-4:]}"
    return user_id.split("@", 1)[0]
