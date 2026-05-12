# WeChat iLink Python SDK

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

`wechat-ilink` is a Python SDK and CLI for receiving and sending WeChat iLink Bot
messages. It provides QR-code login, long-poll message receiving, contact caching,
text messaging, and media upload/download for images, voice, files, and videos.

This project does **not** automate the desktop WeChat client and does **not** use
Web WeChat. It talks to the WeChat iLink Bot HTTP API, so it is subject to the
same upstream platform limits. A peer normally needs to message the bot before
you can discover their `user_id`, and outbound delivery can be blocked by the
24-hour conversation window or other iLink Bot limits.

## Highlights

- High-level Python client: `WeChatClient`
- Low-level protocol wrapper: `ILinkAPI`
- QR login with persistent local session storage
- Long-poll receiving with cursor persistence
- Text send/receive
- Image, voice, file, and video send/receive
- WeChat CDN upload/download with AES-128-ECB media encryption
- Contact cache with `context_token` tracking
- CLI commands for login, listening, sending, contacts, and logout
- Simple examples for echo bots, sending text, sending media, and downloading media

## Installation

From a local checkout:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
```

For development:

```powershell
pip install -e ".[dev]"
```

Requirements:

- Python 3.10 or newer
- Network access to `ilinkai.weixin.qq.com`
- A WeChat account that can scan and confirm the iLink login QR code

## Quick Start

Run the echo bot:

```powershell
python examples\echo_bot.py
```

The example prints a terminal QR code, writes `login-qrcode.png`, and prints a
fallback URL:

```text
If the QR code cannot be scanned, open this URL on another device: ...
```

After login, send a text or media message to the bot. Text is echoed as text.
Images, voice messages, files, and videos are downloaded and sent back as media.

## CLI Usage

Log in:

```powershell
wechat-ilink login
```

Listen for inbound messages:

```powershell
wechat-ilink listen
```

The default CLI poll timeout is 5 seconds, so `Ctrl+C` exits cleanly without a
long traceback. Use `--poll-timeout` to change it:

```powershell
wechat-ilink listen --poll-timeout 2
```

Listen and download inbound media:

```powershell
wechat-ilink listen --download-media
```

List cached contacts:

```powershell
wechat-ilink contacts
```

Send text:

```powershell
wechat-ilink send --to "Contact name or user_id" "Hello from Python"
```

Send media:

```powershell
wechat-ilink send-media --to "Contact name or user_id" --kind image .\photo.jpg
wechat-ilink send-media --to "Contact name or user_id" --kind video .\clip.mp4
wechat-ilink send-media --to "Contact name or user_id" --kind file .\report.pdf
wechat-ilink send-media --to "Contact name or user_id" --kind voice .\voice.mp3
```

Check status:

```powershell
wechat-ilink status
```

Clear the saved login session:

```powershell
wechat-ilink logout
```

## SDK Usage

### Log in

```python
from pathlib import Path

from wechat_ilink import WeChatClient
from wechat_ilink.qr import extract_qr_url, print_terminal_qr

client = WeChatClient()

if not client.logged_in:
    def on_qrcode(data: dict) -> None:
        client.save_qrcode_image(data, Path("login-qrcode.png"))
        qr_url = extract_qr_url(data)
        if qr_url:
            print_terminal_qr(qr_url)
            print(f"If the QR code cannot be scanned, open this URL on another device: {qr_url}")

    client.login(on_qrcode=on_qrcode, on_status=lambda status, _: print(status))
```

### Receive Messages

```python
from wechat_ilink import WeChatClient

client = WeChatClient()

for message in client.listen(timeout=5, download_media=True):
    if message.is_inbound:
        print(message.from_user_id, message.text)
        for attachment in message.media:
            print(attachment.kind, attachment.local_path)
```

### Send Text

```python
from wechat_ilink import WeChatClient

client = WeChatClient()
client.send_text("Contact name or user_id", "Hello from the SDK")
```

### Send Media

```python
from wechat_ilink import WeChatClient

client = WeChatClient()

client.send_image("Contact name or user_id", "photo.jpg")
client.send_video("Contact name or user_id", "clip.mp4")
client.send_file("Contact name or user_id", "report.pdf")
client.send_voice("Contact name or user_id", "voice.mp3")
```

## Examples

```text
examples/
  echo_bot.py        Echo text and media back to the sender
  send_text.py       Send a text message
  send_media.py      Send image, voice, file, or video media
  download_media.py  Listen and save inbound media
```

Run an example:

```powershell
python examples\echo_bot.py
python examples\send_text.py --to "Contact name or user_id" "Hello"
python examples\send_media.py --to "Contact name or user_id" --kind image .\photo.jpg
python examples\download_media.py
```

## Storage

By default, local state is stored in:

```text
~/.wechat-ilink
```

The directory contains:

- `session.json`: bot token, base URL, sync cursor, and account IDs
- `contacts.json`: cached contacts and context tokens
- `media/`: downloaded media files

Override the location with:

```powershell
$env:WECHAT_ILINK_HOME="D:\wechat-ilink-data"
```

Or per CLI command:

```powershell
wechat-ilink --data-dir D:\wechat-ilink-data status
wechat-ilink status --data-dir D:\wechat-ilink-data
```

Keep this directory private. Session files contain bot credentials.

## Architecture

```text
WeChat user
  -> iLink Bot API
  -> ILinkAPI       Low-level HTTP transport and API response handling
  -> WeChatClient  Login, contact cache, message parsing, media helpers
  -> CLI/examples  User-facing tools built on the SDK
```

Core modules:

```text
src/wechat_ilink/
  api.py          Low-level iLink HTTP client
  client.py       High-level SDK
  media.py        AES/CDN media upload and download
  models.py       Public dataclasses and enums
  qr.py           QR URL extraction, PNG generation, terminal QR printing
  storage.py      Local file persistence
  cli.py          Command line interface
```

## Media Support

Inbound media is represented as `MediaAttachment`. When `download_media=True`,
attachments are downloaded, decrypted, and saved under the media directory.

Outbound media is uploaded to the WeChat CDN first, then referenced in an iLink
message item. The SDK supports:

- `MediaKind.IMAGE`
- `MediaKind.VOICE`
- `MediaKind.FILE`
- `MediaKind.VIDEO`

Voice delivery depends on upstream iLink behavior. If a voice message is not
accepted by the platform, send the audio as a file attachment instead.

## Known Limits

- This is an iLink Bot client, not a desktop WeChat automation tool.
- A peer usually has to message the bot before the SDK can cache their `user_id`.
- Outbound sending can be blocked by the upstream 24-hour conversation window.
- Group-specific features, mentions, stickers, cards, and location messages are
  not implemented in this first version.
- iLink is not a formally documented public API surface; fields may change.

## Troubleshooting

### `Contact not found`

Ask the peer to send a message to the bot first, then run:

```powershell
wechat-ilink listen
wechat-ilink contacts
```

### `ReadTimeout` while listening

Long-poll timeouts are normal. The SDK treats polling timeouts as an empty poll.
If you want faster `Ctrl+C` response, lower the timeout:

```powershell
wechat-ilink listen --poll-timeout 2
```

### QR code cannot be scanned

Use the fallback URL printed by `wechat-ilink login` or `examples/echo_bot.py`:

```text
If the QR code cannot be scanned, open this URL on another device: ...
```

### Media send fails

Make sure the file exists, the account is still logged in, and the peer is within
the send window. For voice files, try sending the same audio as `--kind file`.

## Development

Install development dependencies:

```powershell
pip install -e ".[dev]"
```

Run checks:

```powershell
python -B -m ruff check --no-cache .
python -B -m pytest -q -p no:cacheprovider
python -B -m compileall src examples tests
```

Build a wheel:

```powershell
python -B -m pip wheel . -w dist
```

## Security

Do not commit session files, QR images, logs, or downloaded media. The repository
`.gitignore` excludes common local artifacts, but you should still review changes
before publishing.

## License

MIT. See [LICENSE](LICENSE).
