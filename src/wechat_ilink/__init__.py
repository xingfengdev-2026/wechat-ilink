from .client import WeChatClient
from .exceptions import (
    ILinkAPIError,
    ILinkAuthError,
    ILinkError,
    ILinkMediaError,
    ILinkNotLoggedIn,
)
from .models import Contact, LoginSession, MediaAttachment, Message, MessageItem, UploadedMedia

__all__ = [
    "Contact",
    "ILinkAPIError",
    "ILinkAuthError",
    "ILinkError",
    "ILinkMediaError",
    "ILinkNotLoggedIn",
    "LoginSession",
    "MediaAttachment",
    "Message",
    "MessageItem",
    "UploadedMedia",
    "WeChatClient",
]

__version__ = "0.1.0"
