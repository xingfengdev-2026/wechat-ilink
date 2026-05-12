from __future__ import annotations

from pathlib import Path

from wechat_ilink import WeChatClient
from wechat_ilink.qr import extract_qr_url


def test_save_qrcode_image_from_url(tmp_path: Path) -> None:
    target = tmp_path / "login.png"
    client = WeChatClient()

    saved = client.save_qrcode_image({"qrcode_img_content": "https://example.com/scan?q=abc"}, target)

    assert saved == target
    assert target.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_extract_qr_url_prefers_qrcode_img_content_url() -> None:
    assert extract_qr_url({"qrcode_img_content": "https://example.com/a", "url": "https://example.com/b"}) == (
        "https://example.com/a"
    )
