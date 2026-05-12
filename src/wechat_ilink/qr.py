from __future__ import annotations

import base64
import binascii
from pathlib import Path

import qrcode


def extract_qr_url(qr_data: dict) -> str:
    content = qr_data.get("qrcode_img_content") or qr_data.get("qrcode_img") or ""
    if isinstance(content, str) and content.startswith(("http://", "https://")):
        return content
    return qr_data.get("url") or ""


def save_qr_image(qr_data: dict, path: str | Path) -> Path:
    target = Path(path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    content = qr_data.get("qrcode_img_content") or qr_data.get("qrcode_img")
    if content:
        if isinstance(content, str) and content.startswith(("http://", "https://")):
            qrcode.make(content).save(target)
            return target
        if isinstance(content, str):
            if "," in content and content.strip().startswith("data:"):
                content = content.split(",", 1)[1]
            try:
                target.write_bytes(base64.b64decode(content, validate=True))
                return target
            except binascii.Error:
                qrcode.make(content).save(target)
                return target

    url = qr_data.get("url")
    if url:
        qrcode.make(url).save(target)
        return target

    raise RuntimeError("QR response contains neither image content nor URL.")


def print_terminal_qr(value: str) -> None:
    qr = qrcode.QRCode(border=1)
    qr.add_data(value)
    qr.make(fit=True)
    qr.print_ascii(tty=False, invert=True)
