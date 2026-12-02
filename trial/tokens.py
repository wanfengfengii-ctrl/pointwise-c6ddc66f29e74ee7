import base64
import hashlib
import hmac
import json

from desk.storage import BusinessError


def _hall_key(hall):
    return hashlib.sha256(f'石桥读剧馆分席试排:{hall}'.encode('utf-8')).digest()


def encode_original(hall, payload):
    body = base64.urlsafe_b64encode(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode('utf-8')).decode('ascii')
    signature = hmac.new(_hall_key(hall), body.encode('ascii'), hashlib.sha256).hexdigest()
    return f'{body}.{signature}'


def decode_original(hall, token, kind, field):
    if not isinstance(token, str) or not token.strip():
        raise BusinessError(f'invalid_{field}', 400)
    try:
        body, signature = token.split('.')
        payload = json.loads(base64.urlsafe_b64decode(body.encode('ascii')).decode('utf-8'))
    except (ValueError, TypeError) as error:
        raise BusinessError(f'invalid_{field}', 400) from error
    expected = hmac.new(_hall_key(hall), body.encode('ascii'), hashlib.sha256).hexdigest()
    if not isinstance(payload, dict) or payload.get('kind') != kind or not hmac.compare_digest(
            signature, expected):
        raise BusinessError(f'{field}_not_recognized')
    return payload
