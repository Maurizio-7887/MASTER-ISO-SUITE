"""Protocollo di lancio Academy: token HMAC con audience e durata limitata.
Nessun dato personale oltre all'identificativo tecnico dell'iscrizione.
"""
import base64
import hashlib
import hmac
import json
import re
import time

COURSE = "global-quality-integrated"
ISSUER = "masterledger-academy"
AUDIENCE = "master-iso-training"
MAX_LAUNCH_SECONDS = 120
MAX_SESSION_SECONDS = 1800

class TokenError(ValueError):
    pass

def _b64(raw):
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

def _decode(value):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise TokenError("encoding")
    try:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except ValueError as exc:
        raise TokenError("encoding") from exc

def sign(claims, secret, domain):
    if len(secret) < 32:
        raise TokenError("secret too short")
    encoded = _b64(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode())
    signature = hmac.new(secret, domain + b":" + encoded.encode("ascii"), hashlib.sha256).digest()
    return encoded + "." + _b64(signature)

def verify(token, secret, domain):
    if len(secret) < 32 or not isinstance(token, str) or len(token) > 4096:
        raise TokenError("token")
    try:
        encoded, sig = token.split(".")
        expected = hmac.new(secret, domain + b":" + encoded.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(_decode(sig), expected):
            raise TokenError("signature")
        data = json.loads(_decode(encoded))
    except (ValueError, UnicodeError, TypeError) as exc:
        raise TokenError("invalid token") from exc
    if not isinstance(data, dict):
        raise TokenError("claims")
    return data

def verify_launch(token, secret, now=None):
    now = int(time.time()) if now is None else int(now)
    data = verify(token, secret, b"academy-iso-launch-v1")
    if set(data) != {"iss","aud","course","sub","iat","exp","until","jti"}:
        raise TokenError("claims")
    if (data["iss"],data["aud"],data["course"]) != (ISSUER,AUDIENCE,COURSE):
        raise TokenError("scope")
    if not isinstance(data["sub"], str) or not re.fullmatch(r"[1-9][0-9]{0,14}",data["sub"]):
        raise TokenError("subject")
    if not isinstance(data["jti"], str) or not re.fullmatch(r"[a-f0-9]{32}",data["jti"]):
        raise TokenError("nonce")
    if any(type(data[k]) is not int for k in ("iat","exp","until")):
        raise TokenError("times")
    if not (data["iat"] <= now+5 and now < data["exp"] <= data["iat"]+MAX_LAUNCH_SECONDS
            and data["exp"] <= data["until"] <= data["iat"]+MAX_SESSION_SECONDS):
        raise TokenError("expiry")
    return data

def grant(tenant, until, secret):
    return sign({"tenant":tenant,"until":until},secret,b"academy-iso-session-v1")

def verify_grant(token, tenant, secret, now=None):
    now = int(time.time()) if now is None else int(now)
    data = verify(token, secret, b"academy-iso-session-v1")
    if set(data)!={"tenant","until"} or data["tenant"]!=tenant or type(data["until"]) is not int:
        raise TokenError("tenant")
    if not now < data["until"] <= now+MAX_SESSION_SECONDS+5:
        raise TokenError("expiry")
    return data
