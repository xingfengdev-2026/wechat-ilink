from __future__ import annotations

import base64

from wechat_ilink.media import decrypt_aes_ecb, decode_media_key, encrypt_aes_ecb
from wechat_ilink.models import MediaKind


def test_aes_ecb_roundtrip() -> None:
    key = b"0123456789abcdef"
    plaintext = b"hello wechat ilink"

    ciphertext = encrypt_aes_ecb(plaintext, key)

    assert ciphertext != plaintext
    assert decrypt_aes_ecb(ciphertext, key) == plaintext


def test_decode_media_key_accepts_hex_and_base64_hex() -> None:
    key = b"0123456789abcdef"
    key_hex = key.hex()

    assert decode_media_key(key_hex, MediaKind.IMAGE) == key
    assert decode_media_key(base64.b64encode(key_hex.encode("ascii")).decode("ascii"), MediaKind.FILE) == key
    assert decode_media_key(base64.b64encode(key).decode("ascii"), MediaKind.IMAGE) == key
