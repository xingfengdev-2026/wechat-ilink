from __future__ import annotations

import requests

from wechat_ilink import WeChatClient


class TimeoutAPI:
    def get_updates(self, *, timeout: int):
        raise requests.exceptions.ReadTimeout("simulated timeout")


def test_poll_once_treats_read_timeout_as_empty_poll() -> None:
    client = WeChatClient(api=TimeoutAPI())
    client.session.bot_token = "token"

    assert client.poll_once(timeout=2) == []
