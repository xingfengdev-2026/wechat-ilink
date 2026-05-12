from __future__ import annotations

from wechat_ilink import WeChatClient


def test_parse_text_and_image_message() -> None:
    client = WeChatClient()

    message = client.parse_message(
        {
            "message_type": 1,
            "from_user_id": "user@im.wechat",
            "context_token": "ctx",
            "item_list": [
                {"type": 1, "text_item": {"text": "hello"}},
                {
                    "type": 2,
                    "image_item": {
                        "aeskey": "30313233343536373839616263646566",
                        "media": {"encrypt_query_param": "abc", "aes_key": "ignored"},
                    },
                },
            ],
        }
    )

    assert message.is_inbound
    assert message.text == "hello [image]"
    assert len(message.media) == 1
    assert message.media[0].kind.value == "image"
