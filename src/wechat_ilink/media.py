from __future__ import annotations

import base64
import hashlib
import mimetypes
import os
import time
import urllib.parse
from pathlib import Path
from typing import Any

import requests
from Crypto.Cipher import AES

from .api import ILinkAPI
from .constants import (
    CDN_BASE_URL,
    ITEM_TYPE_FILE,
    ITEM_TYPE_IMAGE,
    ITEM_TYPE_VIDEO,
    ITEM_TYPE_VOICE,
    UPLOAD_MEDIA_FILE,
    UPLOAD_MEDIA_IMAGE,
    UPLOAD_MEDIA_VIDEO,
    UPLOAD_MEDIA_VOICE,
)
from .exceptions import ILinkMediaError
from .models import MediaAttachment, MediaKind, UploadedMedia


UPLOAD_TYPE_BY_KIND = {
    MediaKind.IMAGE: UPLOAD_MEDIA_IMAGE,
    MediaKind.VIDEO: UPLOAD_MEDIA_VIDEO,
    MediaKind.FILE: UPLOAD_MEDIA_FILE,
    MediaKind.VOICE: UPLOAD_MEDIA_VOICE,
}

ITEM_FIELD_BY_KIND = {
    MediaKind.IMAGE: "image_item",
    MediaKind.VIDEO: "video_item",
    MediaKind.FILE: "file_item",
    MediaKind.VOICE: "voice_item",
}


def encrypt_aes_ecb(plaintext: bytes, key: bytes) -> bytes:
    if len(key) != 16:
        raise ILinkMediaError(f"AES-128 key must be 16 bytes, got {len(key)}")
    pad_len = 16 - (len(plaintext) % 16)
    padded = plaintext + bytes([pad_len]) * pad_len
    return AES.new(key, AES.MODE_ECB).encrypt(padded)


def decrypt_aes_ecb(ciphertext: bytes, key: bytes) -> bytes:
    if len(key) != 16:
        raise ILinkMediaError(f"AES-128 key must be 16 bytes, got {len(key)}")
    padded = AES.new(key, AES.MODE_ECB).decrypt(ciphertext)
    if not padded:
        raise ILinkMediaError("Cannot unpad empty plaintext")
    pad_len = padded[-1]
    if pad_len < 1 or pad_len > 16 or padded[-pad_len:] != bytes([pad_len]) * pad_len:
        raise ILinkMediaError("Invalid PKCS7 padding")
    return padded[:-pad_len]


def padded_size(size: int) -> int:
    return size + (16 - (size % 16))


def guess_media_kind(path: str | Path) -> MediaKind:
    mime = mimetypes.guess_type(str(path))[0] or ""
    suffix = Path(path).suffix.lower()
    if mime.startswith("image/"):
        return MediaKind.IMAGE
    if mime.startswith("video/"):
        return MediaKind.VIDEO
    if mime.startswith("audio/") or suffix in {".silk", ".amr", ".opus"}:
        return MediaKind.VOICE
    return MediaKind.FILE


def upload_media(
    api: ILinkAPI,
    path: str | Path,
    *,
    to_user_id: str,
    kind: MediaKind | None = None,
    cdn_base_url: str = CDN_BASE_URL,
    timeout: int = 60,
) -> UploadedMedia:
    file_path = Path(path).expanduser().resolve()
    if not file_path.is_file():
        raise ILinkMediaError(f"Media file does not exist: {file_path}")

    media_kind = kind or guess_media_kind(file_path)
    plaintext = file_path.read_bytes()
    aes_key = os.urandom(16)
    ciphertext = encrypt_aes_ecb(plaintext, aes_key)
    filekey = hashlib.md5(plaintext[:1024] + str(time.time()).encode("ascii")).hexdigest()

    upload_req = {
        "filekey": filekey,
        "media_type": UPLOAD_TYPE_BY_KIND[media_kind],
        "to_user_id": to_user_id,
        "rawsize": len(plaintext),
        "rawfilemd5": hashlib.md5(plaintext).hexdigest(),
        "filesize": len(ciphertext),
        "no_need_thumb": True,
        "aeskey": aes_key.hex(),
    }
    upload_resp = api.get_upload_url(upload_req)
    upload_param = upload_resp.get("upload_param")
    cdn_upload_url = upload_resp.get("upload_full_url")
    if not cdn_upload_url:
        if not upload_param:
            raise ILinkMediaError(f"getuploadurl returned neither upload_full_url nor upload_param: {upload_resp}")
        cdn_upload_url = build_cdn_upload_url(
            cdn_base_url=cdn_base_url,
            upload_param=upload_param,
            filekey=filekey,
        )
    response = api.http.post(
        cdn_upload_url,
        headers={
            "Content-Type": "application/octet-stream",
            "User-Agent": "wechat-ilink-python/0.1",
        },
        data=ciphertext,
        timeout=timeout,
    )
    response.raise_for_status()

    download_param = response.headers.get("X-Encrypted-Param") or response.headers.get("x-encrypted-param")
    if not download_param:
        parsed = urllib.parse.urlparse(cdn_upload_url)
        query = urllib.parse.parse_qs(parsed.query)
        download_param = query.get("encrypted_query_param", [""])[0]
    if not download_param:
        raise ILinkMediaError("CDN upload response is missing x-encrypted-param and upload URL fallback")

    return UploadedMedia(
        filekey=filekey,
        download_param=download_param,
        aes_key_hex=aes_key.hex(),
        plaintext_size=len(plaintext),
        ciphertext_size=len(ciphertext),
        kind=media_kind,
        file_name=file_path.name,
    )


def build_cdn_upload_url(*, cdn_base_url: str, upload_param: str, filekey: str) -> str:
    return (
        f"{cdn_base_url.rstrip('/')}/upload"
        f"?encrypted_query_param={urllib.parse.quote(upload_param)}"
        f"&filekey={urllib.parse.quote(filekey)}"
    )


def build_media_message_item(uploaded: UploadedMedia) -> dict[str, Any]:
    media = {
        "encrypt_query_param": uploaded.download_param,
        "aes_key": base64.b64encode(uploaded.aes_key_hex.encode("ascii")).decode("ascii"),
        "encrypt_type": 1,
    }
    if uploaded.kind == MediaKind.IMAGE:
        return {
            "type": ITEM_TYPE_IMAGE,
            "image_item": {
                "aeskey": uploaded.aes_key_hex,
                "media": media,
                "mid_size": uploaded.ciphertext_size,
            },
        }
    if uploaded.kind == MediaKind.VIDEO:
        return {
            "type": ITEM_TYPE_VIDEO,
            "video_item": {
                "media": media,
                "video_size": uploaded.ciphertext_size,
            },
        }
    if uploaded.kind == MediaKind.VOICE:
        return {
            "type": ITEM_TYPE_VOICE,
            "voice_item": {
                "media": media,
                "encode_type": voice_encode_type(uploaded.file_name),
                "playtime": 0,
            },
        }
    return {
        "type": ITEM_TYPE_FILE,
        "file_item": {
            "media": media,
            "file_name": uploaded.file_name,
            "len": str(uploaded.plaintext_size),
        },
    }


def voice_encode_type(file_name: str) -> int:
    suffix = Path(file_name).suffix.lower()
    if suffix == ".amr":
        return 5
    if suffix == ".silk":
        return 6
    if suffix == ".mp3":
        return 7
    if suffix in {".ogg", ".opus"}:
        return 8
    return 7


def extract_attachment(item: dict[str, Any]) -> MediaAttachment | None:
    item_type = item.get("type")
    if item_type == ITEM_TYPE_IMAGE:
        raw = item.get("image_item") or item.get("pic_item") or {}
        return _attachment_from_raw(MediaKind.IMAGE, raw, default_name="image")
    if item_type == ITEM_TYPE_VIDEO:
        raw = item.get("video_item") or {}
        return _attachment_from_raw(MediaKind.VIDEO, raw, default_name="video")
    if item_type == ITEM_TYPE_FILE:
        raw = item.get("file_item") or {}
        return _attachment_from_raw(MediaKind.FILE, raw, default_name=raw.get("file_name") or "file")
    if item_type == ITEM_TYPE_VOICE:
        raw = item.get("voice_item") or {}
        attachment = _attachment_from_raw(MediaKind.VOICE, raw, default_name="voice")
        return attachment
    return None


def download_attachment(
    attachment: MediaAttachment,
    *,
    output_dir: str | Path,
    cdn_base_url: str = CDN_BASE_URL,
    http: requests.Session | None = None,
    timeout: int = 60,
) -> Path:
    if not attachment.encrypted_query_param or not attachment.aes_key:
        raise ILinkMediaError("Attachment is missing CDN parameters")

    client = http or requests.Session()
    url = f"{cdn_base_url.rstrip('/')}/download?encrypted_query_param={attachment.encrypted_query_param}"
    response = client.get(url, timeout=timeout)
    response.raise_for_status()

    key = decode_media_key(attachment.aes_key, attachment.kind)
    plaintext = decrypt_aes_ecb(response.content, key)
    output_path = unique_output_path(output_dir, attachment.file_name, plaintext, attachment.kind)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(plaintext)
    attachment.local_path = output_path
    return output_path


def decode_media_key(value: str, kind: MediaKind) -> bytes:
    if not value:
        raise ILinkMediaError("Empty media AES key")
    if len(value) == 32:
        try:
            decoded_hex = bytes.fromhex(value)
        except ValueError:
            decoded_hex = b""
        if len(decoded_hex) == 16:
            return decoded_hex
    try:
        raw = base64.b64decode(value)
    except Exception as exc:
        raise ILinkMediaError("Invalid base64 media AES key") from exc

    if len(raw) == 16:
        return raw
    try:
        decoded = bytes.fromhex(raw.decode("ascii"))
    except Exception as exc:
        raise ILinkMediaError(f"Invalid {kind.value} media AES key encoding") from exc
    if len(decoded) != 16:
        raise ILinkMediaError(f"Invalid {kind.value} media AES key length")
    return decoded


def unique_output_path(output_dir: str | Path, file_name: str, data: bytes, kind: MediaKind) -> Path:
    root = Path(output_dir).expanduser().resolve()
    safe_name = sanitize_filename(file_name)
    if "." not in safe_name:
        safe_name = f"{safe_name}.{detect_extension(data, kind)}"
    digest = hashlib.md5(data[:4096]).hexdigest()[:10]
    stem = Path(safe_name).stem
    suffix = Path(safe_name).suffix
    return root / f"{int(time.time())}_{stem}_{digest}{suffix}"


def sanitize_filename(file_name: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in "._- " else "_" for char in file_name).strip()
    return cleaned or "media"


def detect_extension(data: bytes, kind: MediaKind) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"GIF8"):
        return "gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"\x00\x00\x00") and b"ftyp" in data[:16]:
        return "mp4"
    if data.startswith(b"ID3") or data.startswith(b"\xff\xfb"):
        return "mp3"
    return {"image": "jpg", "video": "mp4", "voice": "bin", "file": "bin"}[kind.value]


def _attachment_from_raw(kind: MediaKind, raw: dict[str, Any], *, default_name: str) -> MediaAttachment | None:
    media = raw.get("media") or raw.get("mid") or raw.get("thumb_media") or {}
    encrypted_query_param = (
        media.get("encrypt_query_param")
        or raw.get("encrypt_query_param")
        or raw.get("encrypted_query_param")
        or raw.get("url")
        or ""
    )
    aes_key = raw.get("aeskey") or media.get("aes_key") or raw.get("aes_key") or ""
    if not encrypted_query_param and not aes_key:
        return None

    size = raw.get("mid_size") or raw.get("video_size") or raw.get("thumb_size") or raw.get("len")
    try:
        parsed_size = int(size) if size is not None else None
    except (TypeError, ValueError):
        parsed_size = None

    return MediaAttachment(
        kind=kind,
        file_name=raw.get("file_name") or default_name,
        encrypted_query_param=encrypted_query_param,
        aes_key=aes_key,
        size=parsed_size,
        raw=raw,
    )
