from __future__ import annotations

from pathlib import Path

from wechat_ilink.media import upload_media
from wechat_ilink.models import MediaKind


class FakeResponse:
    def __init__(self) -> None:
        self.headers = {}

    def raise_for_status(self) -> None:
        return None


class FakeHttp:
    def __init__(self) -> None:
        self.post_url = ""

    def post(self, url, **kwargs):
        self.post_url = url
        return FakeResponse()


class FakeAPI:
    def __init__(self) -> None:
        self.http = FakeHttp()

    def get_upload_url(self, payload):
        return {
            "upload_full_url": (
                "https://novac2c.cdn.weixin.qq.com/c2c/upload?"
                "encrypted_query_param=fallback-param&filekey=abc&taskid=task"
            )
        }


def test_upload_media_accepts_upload_full_url_without_upload_param(tmp_path: Path) -> None:
    media_path = tmp_path / "image.jpg"
    media_path.write_bytes(b"\xff\xd8\xff" + b"image-content" * 10)
    api = FakeAPI()

    uploaded = upload_media(api, media_path, to_user_id="peer@im.wechat", kind=MediaKind.IMAGE)

    assert api.http.post_url.startswith("https://novac2c.cdn.weixin.qq.com/c2c/upload")
    assert uploaded.download_param == "fallback-param"
