"""Shared User-Agent policy for Displacement Curve collectors.

Non-SEC hosts receive a generic project User-Agent with no contact email.
SEC EDGAR (*.sec.gov) requests read SEC_CONTACT_UA (or PAI_CONTACT_UA) from the
environment and fail loudly if unset so no contact address is ever hardcoded in
the public repository.
"""

import os
from urllib.parse import urlparse

GENERIC_USER_AGENT = "DisplacementCurve/1.0 (+https://github.com/jschulman/displacement-curve)"


def is_sec_host(url):
    host = (urlparse(url).hostname or "").lower() if url else ""
    return host == "sec.gov" or host.endswith(".sec.gov")


def sec_user_agent(url=None):
    """Return the appropriate User-Agent for `url`.

    When `url` is None or targets sec.gov / *.sec.gov, requires SEC_CONTACT_UA
    (or PAI_CONTACT_UA) in the environment and raises RuntimeError if missing.
    All non-SEC hosts receive GENERIC_USER_AGENT.
    """
    if url is not None and not is_sec_host(url):
        return GENERIC_USER_AGENT

    contact = (
        os.environ.get("SEC_CONTACT_UA")
        or os.environ.get("PAI_CONTACT_UA")
        or ""
    ).strip()
    if not contact:
        raise RuntimeError(
            "SEC_CONTACT_UA (or PAI_CONTACT_UA) environment variable is required "
            "for *.sec.gov requests."
        )
    if " " in contact or "(" in contact:
        return contact
    return f"DisplacementCurve/1.0 ({contact})"
