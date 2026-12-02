import json

from desk.storage import BusinessError, nonempty, valid_seat
from trial.tokens import decode_original, encode_original

RECEIPT_KINDS = ('single', 'joint', 'return')


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _read_installed(db, hall, item_id):
    row = db.execute('SELECT * FROM seat_items WHERE hall = ? AND item_id = ?',
                     (hall, item_id)).fetchone()
    return dict(row) if row is not None else None


def _read_operation(db, hall, item_id, op_id):
    row = db.execute('''SELECT kind, request_json, result_json FROM seat_operations
                        WHERE hall = ? AND item_id = ? AND op_id = ?''',
                     (hall, item_id, op_id)).fetchone()
    return dict(row) if row is not None else None


def _replay(db, hall, item_id, op_id, kind, request):
    existing = _read_operation(db, hall, item_id, op_id)
    if existing is None:
        return None
    if existing['request_json'] != _canonical(request):
        raise BusinessError(f'{kind}_parameters_changed')
    return json.loads(existing['result_json'])


def _store_operation(db, hall, item_id, op_id, kind, request, result):
    db.execute('''INSERT INTO seat_operations(hall, item_id, op_id, kind, request_json, result_json)
                  VALUES (?, ?, ?, ?, ?, ?)''',
               (hall, item_id, op_id, kind, _canonical(request),
                json.dumps(result, ensure_ascii=False)))


def _installed_or_404(db, hall, item_id):
    installed = _read_installed(db, hall, item_id)
    if installed is None:
        raise BusinessError('unknown_item', 404)
    return installed


def install_ticket(db, hall, seat, op_id, ticket):
    valid_seat(seat)
    nonempty(op_id, 'op_id')
    payload = decode_original(hall, nonempty(ticket, 'ticket'), 'ticket', 'ticket')
    if payload.get('seat') != seat:
        raise BusinessError('wrong_seat')
    item_id = payload['item_id']
    request = {'seat': seat, 'op_id': op_id, 'ticket': ticket}
    replay = _replay(db, hall, item_id, op_id, 'install', request)
    if replay is not None:
        return replay
    installed = _read_installed(db, hall, item_id)
    if installed is not None and installed['ticket'] != ticket:
        raise BusinessError('item_already_installed')
    result = {'status': 'installed', 'item_id': item_id, 'seat': seat}
    if installed is None:
        db.execute('''INSERT INTO seat_items(hall, item_id, seat, ticket, payload)
                      VALUES (?, ?, ?, ?, ?)''',
                   (hall, item_id, seat, ticket, json.dumps(payload, ensure_ascii=False)))
    _store_operation(db, hall, item_id, op_id, 'install', request, result)
    return result


def single_call(db, hall, item_id, seat, op_id, text):
    valid_seat(seat)
    nonempty(item_id, 'item_id')
    nonempty(op_id, 'op_id')
    nonempty(text, 'text')
    installed = _installed_or_404(db, hall, item_id)
    request = {'item_id': item_id, 'seat': seat, 'op_id': op_id, 'text': text}
    replay = _replay(db, hall, item_id, op_id, 'single', request)
    if replay is not None:
        return replay
    if installed['terminal'] is not None:
        raise BusinessError('trial_part_already_returned')
    if installed['single_json'] is not None:
        raise BusinessError('single_already_called')
    payload = json.loads(installed['payload'])
    receipt = f"{payload['nonce']}-{seat}-single"
    single = {'op_id': op_id, 'text': text, 'receipt': receipt}
    result = {'status': 'called', 'item_id': item_id, 'seat': seat, **single}
    db.execute('UPDATE seat_items SET single_json = ? WHERE hall = ? AND item_id = ?',
               (json.dumps(single, ensure_ascii=False), hall, item_id))
    _store_operation(db, hall, item_id, op_id, 'single', request, result)
    return result


def joint_call(db, hall, item_id, seat, op_id, originals):
    valid_seat(seat)
    nonempty(item_id, 'item_id')
    nonempty(op_id, 'op_id')
    if not isinstance(originals, list) or len(originals) != 2:
        raise BusinessError('two_originals_required', 400)
    shared, single_receipt = originals
    if not isinstance(shared, dict):
        raise BusinessError('invalid_originals', 400)
    nonempty(single_receipt, 'originals')
    installed = _installed_or_404(db, hall, item_id)
    request = {'item_id': item_id, 'seat': seat, 'op_id': op_id, 'originals': originals}
    replay = _replay(db, hall, item_id, op_id, 'joint', request)
    if replay is not None:
        return replay
    if installed['terminal'] is not None:
        raise BusinessError('trial_part_already_returned')
    payload = json.loads(installed['payload'])
    if _canonical(shared) != _canonical(payload['shared']):
        raise BusinessError('shared_original_mismatch')
    single = json.loads(installed['single_json']) if installed['single_json'] is not None else None
    if single is None:
        raise BusinessError('single_not_called')
    if single_receipt != single['receipt']:
        raise BusinessError('single_receipt_mismatch')
    text = payload['shared']['text'] + '\n' + single['text']
    receipt = f"{payload['nonce']}-{seat}-joint"
    official = payload['policy'] == 'designated' and payload.get('official_seat') == seat
    joint = {'op_id': op_id, 'text': text, 'receipt': receipt,
             'originals': [shared, single_receipt]}
    terminal = encode_original(hall, {'kind': 'terminal', 'item_id': item_id, 'seat': seat,
                                      'nonce': payload['nonce'], 'single': single, 'joint': joint,
                                      'official': official, 'returned': False})
    result = {'status': 'called', 'item_id': item_id, 'seat': seat, 'op_id': op_id, 'text': text,
              'receipt': receipt, 'originals': [shared, single_receipt],
              'official': official, 'terminal': terminal}
    db.execute('UPDATE seat_items SET joint_json = ?, terminal = ? WHERE hall = ? AND item_id = ?',
               (json.dumps(joint, ensure_ascii=False), terminal, hall, item_id))
    _store_operation(db, hall, item_id, op_id, 'joint', request, result)
    return result


def return_part(db, hall, item_id, seat, op_id):
    valid_seat(seat)
    nonempty(item_id, 'item_id')
    nonempty(op_id, 'op_id')
    installed = _installed_or_404(db, hall, item_id)
    request = {'item_id': item_id, 'seat': seat, 'op_id': op_id}
    replay = _replay(db, hall, item_id, op_id, 'return', request)
    if replay is not None:
        return replay
    if installed['terminal'] is not None:
        result = {'status': 'returned', 'item_id': item_id, 'seat': seat, 'op_id': op_id,
                  'terminal': installed['terminal']}
        _store_operation(db, hall, item_id, op_id, 'return', request, result)
        return result
    payload = json.loads(installed['payload'])
    single = json.loads(installed['single_json']) if installed['single_json'] is not None else None
    terminal = encode_original(hall, {'kind': 'terminal', 'item_id': item_id, 'seat': seat,
                                      'nonce': payload['nonce'], 'single': single, 'joint': None,
                                      'official': False, 'returned': True})
    result = {'status': 'returned', 'item_id': item_id, 'seat': seat, 'op_id': op_id,
              'terminal': terminal}
    db.execute('UPDATE seat_items SET terminal = ? WHERE hall = ? AND item_id = ?',
               (terminal, hall, item_id))
    _store_operation(db, hall, item_id, op_id, 'return', request, result)
    return result


def seat_receipt(db, hall, item_id, seat, op_id):
    valid_seat(seat)
    nonempty(item_id, 'item_id')
    nonempty(op_id, 'op_id')
    _installed_or_404(db, hall, item_id)
    existing = _read_operation(db, hall, item_id, op_id)
    if existing is None or existing['kind'] not in RECEIPT_KINDS:
        raise BusinessError('unknown_receipt', 404)
    return json.loads(existing['result_json'])
