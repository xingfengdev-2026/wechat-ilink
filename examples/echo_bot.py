from __future__ import annotations

from pathlib import Path

from wechat_ilink import WeChatClient
from wechat_ilink.exceptions import ILinkError
from wechat_ilink.models import Message
from wechat_ilink.qr import extract_qr_url, print_terminal_qr

POLL_TIMEOUT_SECONDS = 2


def main() -> int:
    client = WeChatClient()
    if not client.logged_in:
        qr_path = Path("login-qrcode.png")

        def on_qrcode(data: dict) -> None:
            client.save_qrcode_image(data, qr_path)
            qr_url = extract_qr_url(data)
            if qr_url:
                print_terminal_qr(qr_url)
            print(f"Scan QR code: {qr_path.resolve()}")
            if qr_url:
                print(f"If the QR code cannot be scanned, open this URL on another device: {qr_url}")

        client.login(on_qrcode=on_qrcode, on_status=lambda status, _: print(status))

    print("Echo bot is running. Press Ctrl+C to stop.")
    for message in client.listen(timeout=POLL_TIMEOUT_SECONDS, download_media=True):
        if not message.is_inbound:
            continue
        print(f"{message.from_user_id}: {message.text}")
        try:
            echo_message(client, message)
        except ILinkError as exc:
            print(f"Failed to echo message: {exc}")

    return 0


def echo_message(client: WeChatClient, message: Message) -> None:
    text = inbound_text_only(message)
    if text:
        client.send_text(message.from_user_id, f"Echo: {text}")

    for attachment in message.media:
        path = attachment.local_path or client.download_attachment(attachment)
        print(f"Echoing {attachment.kind.value}: {path}")
        client.send_media(message.from_user_id, path, kind=attachment.kind)


def inbound_text_only(message: Message) -> str:
    return " ".join(item.text for item in message.items if item.attachment is None and item.text).strip()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nStopped.")
        raise SystemExit(130)
