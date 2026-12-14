"""Push notifications through Pushover, with the keys saved on the account."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from ..models import User

API_URL = "https://api.pushover.net/1/messages.json"


class NotifyError(Exception):
    pass


def enabled(user: User) -> bool:
    return bool(user.pushover_token and user.pushover_user)


def send(user: User, title: str, message: str) -> None:
    """Send if the account has Pushover keys. Raises NotifyError when Pushover says no."""
    if not enabled(user):
        return
    body = urllib.parse.urlencode({
        "token": user.pushover_token, "user": user.pushover_user,
        "title": title, "message": message,
    }).encode()
    try:
        urllib.request.urlopen(API_URL, data=body, timeout=10).close()
    except urllib.error.HTTPError as e:
        try:
            errors = json.load(e).get("errors") or [str(e)]
        except ValueError:
            errors = [str(e)]
        raise NotifyError("; ".join(errors)) from e
    except OSError as e:
        raise NotifyError(str(e)) from e
