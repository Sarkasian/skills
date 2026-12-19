"""Token check for the back-office API."""
import hmac


def check_token(headers, secret):
    """True when the X-Token header matches the configured secret."""
    if not secret:
        return False
    token = headers.get("X-Token", "")
    return hmac.compare_digest(token.encode("utf-8"), secret.encode("utf-8"))
