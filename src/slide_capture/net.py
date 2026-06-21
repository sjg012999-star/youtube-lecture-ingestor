"""Network/TLS helpers shared by the yt-dlp-backed download paths."""

from __future__ import annotations

import os


def ensure_ca_bundle() -> bool:
    """Point OpenSSL at certifi's CA bundle when the interpreter lacks one.

    Some Python builds (notably the python.org macOS installer) ship without a
    usable system CA bundle, so yt-dlp's HTTPS requests fail with
    ``CERTIFICATE_VERIFY_FAILED``. OpenSSL reads ``SSL_CERT_FILE`` when an SSL
    context is created, so setting it here — before yt-dlp makes any request —
    fixes verification without the caller having to export it.

    Respects an existing ``SSL_CERT_FILE`` and is a no-op if certifi isn't
    installed (the system trust store may still work). Returns ``True`` if a
    certifi bundle was applied.
    """
    if os.environ.get("SSL_CERT_FILE"):
        return False
    try:
        import certifi  # noqa: PLC0415
    except ImportError:
        return False
    os.environ["SSL_CERT_FILE"] = certifi.where()
    return True
