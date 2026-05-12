from __future__ import annotations


class ILinkError(Exception):
    """Base exception for this package."""


class ILinkNotLoggedIn(ILinkError):
    """Raised when a request requires a valid bot token."""


class ILinkAuthError(ILinkError):
    """Raised when the stored token is expired or rejected."""


class ILinkAPIError(ILinkError):
    """Raised when iLink returns a non-success response."""

    def __init__(self, message: str, *, ret=None, errcode=None, payload=None) -> None:
        super().__init__(message)
        self.ret = ret
        self.errcode = errcode
        self.payload = payload


class ILinkMediaError(ILinkError):
    """Raised when media upload/download/encryption fails."""
