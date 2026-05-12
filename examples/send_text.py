from __future__ import annotations

import argparse

from wechat_ilink import WeChatClient


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--to", required=True)
    parser.add_argument("text", nargs="+")
    args = parser.parse_args()

    client = WeChatClient()
    client.send_text(args.to, " ".join(args.text))
    print("Message sent.")


if __name__ == "__main__":
    main()
