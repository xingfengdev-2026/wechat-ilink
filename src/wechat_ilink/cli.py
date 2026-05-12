from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from . import __version__
from .client import WeChatClient
from .exceptions import ILinkError
from .models import MediaKind
from .qr import extract_qr_url, print_terminal_qr
from .storage import FileStore


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 130
    except ILinkError as exc:
        print(f"iLink error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wechat-ilink",
        description="WeChat iLink SDK command line tool.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--data-dir", help="Override the state directory for this command.")

    sub = parser.add_subparsers(dest="command", required=True)

    login = sub.add_parser("login", help="Log in by scanning a WeChat QR code.")
    add_subcommand_data_dir(login)
    login.add_argument("--qr-file", help="Path where the QR image should be written.")
    login.add_argument("--timeout", type=int, default=480, help="Maximum seconds to wait for confirmation.")
    login.set_defaults(func=cmd_login)

    listen = sub.add_parser("listen", help="Long-poll and print inbound messages.")
    add_subcommand_data_dir(listen)
    listen.add_argument("--once", action="store_true", help="Poll once and exit.")
    listen.add_argument("--download-media", action="store_true", help="Download inbound media to the media directory.")
    listen.add_argument("--poll-timeout", type=int, default=5, help="Long-poll timeout in seconds.")
    listen.set_defaults(func=cmd_listen)

    send = sub.add_parser("send", help="Send a text message.")
    add_subcommand_data_dir(send)
    send.add_argument("--to", required=True, help="Contact name or iLink user_id.")
    send.add_argument("text", nargs="+", help="Text to send.")
    send.set_defaults(func=cmd_send)

    send_media = sub.add_parser("send-media", help="Send image, voice, file, or video media.")
    add_subcommand_data_dir(send_media)
    send_media.add_argument("--to", required=True, help="Contact name or iLink user_id.")
    send_media.add_argument("--kind", choices=[kind.value for kind in MediaKind], help="Force the media kind.")
    send_media.add_argument("--caption", default="", help="Optional caption sent before the media.")
    send_media.add_argument("path", help="Local media file path.")
    send_media.set_defaults(func=cmd_send_media)

    contacts = sub.add_parser("contacts", help="List cached contacts.")
    add_subcommand_data_dir(contacts)
    contacts.set_defaults(func=cmd_contacts)

    status = sub.add_parser("status", help="Show login and storage status.")
    add_subcommand_data_dir(status)
    status.set_defaults(func=cmd_status)

    logout = sub.add_parser("logout", help="Clear the saved login session.")
    add_subcommand_data_dir(logout)
    logout.set_defaults(func=cmd_logout)

    return parser


def add_subcommand_data_dir(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--data-dir", default=argparse.SUPPRESS, help=argparse.SUPPRESS)


def client_from_args(args: argparse.Namespace) -> WeChatClient:
    return WeChatClient(store=FileStore(args.data_dir))


def cmd_login(args: argparse.Namespace) -> int:
    client = client_from_args(args)
    if client.logged_in:
        print(f"Already logged in: bot_id={client.session.bot_id or '-'} user_id={client.session.user_id or '-'}")
        return 0

    qr_file = Path(args.qr_file).expanduser() if args.qr_file else client.store.root / "login-qrcode.png"

    def on_qrcode(data: dict) -> None:
        path = client.save_qrcode_image(data, qr_file)
        qr_url = extract_qr_url(data)
        if qr_url:
            print_terminal_qr(qr_url)
        print(f"QR code written to: {path}")
        if qr_url:
            print(f"If the QR code cannot be scanned, open this URL on another device: {qr_url}")
        print("Scan the QR code in WeChat and confirm the login request.")

    def on_status(status: str, data: dict) -> None:
        print(login_status_text(status))

    client.login(on_qrcode=on_qrcode, on_status=on_status, timeout=args.timeout)
    print(f"Login confirmed: bot_id={client.session.bot_id or '-'}")
    return 0


def cmd_listen(args: argparse.Namespace) -> int:
    client = client_from_args(args)
    require_login(client)
    print("Listening for messages. Press Ctrl+C to stop.")
    while True:
        messages = client.poll_once(timeout=args.poll_timeout, download_media=args.download_media)
        for message in messages:
            if not message.is_inbound:
                continue
            contact = client.contacts.get(message.from_user_id)
            name = contact.name if contact else message.from_user_id
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {name}: {message.text}", flush=True)
            if args.download_media:
                for attachment in message.media:
                    if attachment.local_path:
                        print(f"  saved {attachment.kind.value}: {attachment.local_path}", flush=True)
        if args.once:
            return 0


def cmd_send(args: argparse.Namespace) -> int:
    client = client_from_args(args)
    require_login(client)
    client.send_text(args.to, " ".join(args.text))
    print("Message sent.")
    return 0


def cmd_send_media(args: argparse.Namespace) -> int:
    client = client_from_args(args)
    require_login(client)
    uploaded = client.send_media(
        args.to,
        args.path,
        kind=args.kind,
        caption=args.caption,
    )
    print(
        "Media sent: "
        f"kind={uploaded.kind.value} file={uploaded.file_name} "
        f"size={uploaded.plaintext_size} encrypted_size={uploaded.ciphertext_size}"
    )
    return 0


def cmd_contacts(args: argparse.Namespace) -> int:
    client = client_from_args(args)
    contacts = client.list_contacts()
    if not contacts:
        print("No cached contacts. Run `wechat-ilink listen` and ask the peer to message the bot first.")
        return 0
    for contact in contacts:
        last_seen = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(contact.last_seen)) if contact.last_seen else "-"
        print(f"{contact.name}\n  user_id: {contact.user_id}\n  last_seen: {last_seen}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    client = client_from_args(args)
    print(f"data_dir: {client.store.root}")
    print(f"logged_in: {client.logged_in}")
    if client.logged_in:
        print(f"bot_id: {client.session.bot_id or '-'}")
        print(f"user_id: {client.session.user_id or '-'}")
        print(f"base_url: {client.session.base_url}")
    return 0


def cmd_logout(args: argparse.Namespace) -> int:
    client = client_from_args(args)
    client.logout()
    print("Saved login session cleared.")
    return 0


def require_login(client: WeChatClient) -> None:
    if not client.logged_in:
        raise RuntimeError("Not logged in. Run `wechat-ilink login` first.")


def login_status_text(status: str) -> str:
    return {
        "wait": "Waiting for scan.",
        "scaned": "Scanned. Confirm the login request in WeChat.",
        "scaned_but_redirect": "Scanned. Switching iLink login region.",
        "confirmed": "Confirmed.",
        "expired": "QR code expired.",
    }.get(status, f"Status: {status}")


if __name__ == "__main__":
    raise SystemExit(main())
