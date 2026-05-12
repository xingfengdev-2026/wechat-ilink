from __future__ import annotations

import base64
import os
import struct
from typing import Any

import requests

from .constants import (
    DEFAULT_LONG_POLL_SECONDS,
    FIXED_BASE_URL,
    ILINK_APP_CLIENT_VERSION,
    ILINK_APP_ID,
    ILINK_CHANNEL_VERSION,
)
from .exceptions import ILinkAPIError, ILinkAuthError, ILinkNotLoggedIn
from .models import LoginSession


def random_wechat_uin() -> str:
    value = struct.unpack("<I", os.urandom(4))[0]
    return base64.b64encode(str(value).encode("ascii")).decode("ascii")


def normalize_bot_id(bot_token: str | None) -> str | None:
    if not bot_token:
        return None
    if "@" in bot_token:
        return bot_token.split("@", 1)[0]
    return bot_token[:12] if len(bot_token) >= 12 else bot_token


class ILinkAPI:
    """Low-level HTTP client for the WeChat iLink Bot API."""

    def __init__(
        self,
        session: LoginSession | None = None,
        *,
        http: requests.Session | None = None,
        channel_version: str = ILINK_CHANNEL_VERSION,
    ) -> None:
        self.session = session or LoginSession(base_url=FIXED_BASE_URL)
        if not self.session.base_url:
            self.session.base_url = FIXED_BASE_URL
        self.http = http or requests.Session()
        self.channel_version = channel_version
        self.login_poll_base_url = FIXED_BASE_URL

    @property
    def logged_in(self) -> bool:
        return self.session.logged_in

    def get_qrcode(self, *, bot_type: str = "3", timeout: int = 15) -> dict[str, Any]:
        response = self.http.get(
            f"{FIXED_BASE_URL}/ilink/bot/get_bot_qrcode",
            params={"bot_type": bot_type},
            headers=self._get_headers(),
            timeout=timeout,
        )
        response.raise_for_status()
        return response.json()

    def poll_qrcode_status(self, qrcode: str, *, timeout: int = 45) -> dict[str, Any]:
        response = self.http.get(
            f"{self.login_poll_base_url}/ilink/bot/get_qrcode_status",
            params={"qrcode": qrcode},
            headers=self._get_headers(),
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()

        status = data.get("status")
        if status == "scaned_but_redirect":
            redirect_host = data.get("redirect_host")
            if redirect_host:
                self.login_poll_base_url = f"https://{redirect_host}"
        elif status == "expired":
            self.login_poll_base_url = FIXED_BASE_URL
        elif status == "confirmed":
            self.session.bot_token = data["bot_token"]
            self.session.base_url = data.get("baseurl") or FIXED_BASE_URL
            self.session.bot_id = data.get("ilink_bot_id") or normalize_bot_id(self.session.bot_token)
            self.session.user_id = data.get("ilink_user_id")
            self.session.sync_buf = ""
            self.login_poll_base_url = FIXED_BASE_URL

        return data

    def get_updates(self, *, timeout: int = DEFAULT_LONG_POLL_SECONDS) -> dict[str, Any]:
        return self.post_json(
            "ilink/bot/getupdates",
            {"get_updates_buf": self.session.sync_buf},
            timeout=timeout + 10,
        )

    def send_message(self, payload: dict[str, Any], *, timeout: int = 15) -> dict[str, Any]:
        return self.post_json("ilink/bot/sendmessage", payload, timeout=timeout)

    def get_upload_url(self, payload: dict[str, Any], *, timeout: int = 15) -> dict[str, Any]:
        return self.post_json("ilink/bot/getuploadurl", payload, timeout=timeout)

    def get_config(self, user_id: str, context_token: str = "", *, timeout: int = 10) -> dict[str, Any]:
        return self.post_json(
            "ilink/bot/getconfig",
            {"ilink_user_id": user_id, "context_token": context_token},
            timeout=timeout,
        )

    def send_typing(self, user_id: str, typing_ticket: str, status: int = 1, *, timeout: int = 10) -> dict[str, Any]:
        return self.post_json(
            "ilink/bot/sendtyping",
            {"ilink_user_id": user_id, "typing_ticket": typing_ticket, "status": status},
            timeout=timeout,
        )

    def post_json(self, path: str, payload: dict[str, Any], *, timeout: int = 15) -> dict[str, Any]:
        if not self.session.bot_token:
            raise ILinkNotLoggedIn("Not logged in. Run `wechat-ilink login` first.")

        response = self.http.post(
            f"{self.session.base_url.rstrip('/')}/{path.lstrip('/')}",
            headers=self._json_headers(),
            json={**payload, "base_info": {"channel_version": self.channel_version}},
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
        self._raise_for_api_error(data)
        return data

    def _raise_for_api_error(self, data: dict[str, Any]) -> None:
        ret = data.get("ret", 0)
        errcode = data.get("errcode", 0)
        if ret == 0 and errcode in (0, None, ""):
            return
        if ret in (-1, 401, 403) or errcode in (-14, 401, 403, "TokenExpired"):
            raise ILinkAuthError(f"iLink authentication failed: ret={ret}, errcode={errcode}")
        if ret == -2:
            raise ILinkAPIError(
                "iLink delivery limit hit. The peer may need to message the bot again before you can send.",
                ret=ret,
                errcode=errcode,
                payload=data,
            )
        raise ILinkAPIError(
            f"iLink API returned an error: ret={ret}, errcode={errcode}, errmsg={data.get('errmsg')}",
            ret=ret,
            errcode=errcode,
            payload=data,
        )

    @staticmethod
    def _get_headers() -> dict[str, str]:
        return {
            "iLink-App-Id": ILINK_APP_ID,
            "iLink-App-ClientVersion": str(ILINK_APP_CLIENT_VERSION),
        }

    def _json_headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "AuthorizationType": "ilink_bot_token",
            "Authorization": f"Bearer {self.session.bot_token}",
            "X-WECHAT-UIN": random_wechat_uin(),
            "iLink-App-Id": ILINK_APP_ID,
            "iLink-App-ClientVersion": str(ILINK_APP_CLIENT_VERSION),
        }
