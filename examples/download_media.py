from __future__ import annotations

from wechat_ilink import WeChatClient


def main() -> None:
    client = WeChatClient()
    print("Listening and downloading media. Press Ctrl+C to stop.")
    for message in client.listen(download_media=True):
        if not message.is_inbound:
            continue
        print(f"{message.from_user_id}: {message.text}")
        for attachment in message.media:
            print(f"Saved {attachment.kind.value}: {attachment.local_path}")


if __name__ == "__main__":
    main()
