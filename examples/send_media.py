from __future__ import annotations

import argparse

from wechat_ilink import WeChatClient
from wechat_ilink.models import MediaKind


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--to", required=True)
    parser.add_argument("--kind", choices=[kind.value for kind in MediaKind])
    parser.add_argument("--caption", default="")
    parser.add_argument("path")
    args = parser.parse_args()

    client = WeChatClient()
    uploaded = client.send_media(args.to, args.path, kind=args.kind, caption=args.caption)
    print(f"Sent {uploaded.kind.value}: {uploaded.file_name}")


if __name__ == "__main__":
    main()
