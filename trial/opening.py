import json
import secrets

from desk.original_receipt import read_original_receipt
from desk.storage import BusinessError, SEATS, nonempty, valid_seat
from handover.roster import read_shift
from trial.meta import read_policy
from trial.state import read_open_item_by_op, read_shift_trial_item, read_trial_item
from trial.tokens import encode_original


def trial_policy(db, hall):
    return {'status': 'announced', 'policy': read_policy(db, hall)}


def _shared_call_verified(db, hall, receipt):
    row = db.execute('''SELECT 1 FROM verified_results
                        WHERE hall = ? AND prompt_id = ? AND outcome = 'called' AND receipt_op = ?''',
                     (hall, receipt.line.prompt_id, receipt.op_id)).fetchone()
    return row is not None


def open_trial(db, hall, shift, item_id, op_id, shared_op_id, official_seat=None):
    nonempty(shift, 'shift')
    nonempty(item_id, 'item_id')
    nonempty(op_id, 'op_id')
    nonempty(shared_op_id, 'shared_op_id')
    policy = read_policy(db, hall)
    if policy == 'designated':
        if official_seat is None:
            raise BusinessError('official_seat_required', 400)
        valid_seat(official_seat)
    elif official_seat is not None:
        raise BusinessError('official_seat_unexpected', 400)

    opened = read_open_item_by_op(db, hall, op_id)
    if opened is not None:
        if (opened['shift'], opened['item_id'], opened['shared_op_id'], opened['official_seat']) != (
                shift, item_id, shared_op_id, official_seat):
            raise BusinessError('open_parameters_changed')
        return json.loads(opened['open_result'])
    params = {'shift': shift, 'item_id': item_id, 'shared_op_id': shared_op_id,
              'official_seat': official_seat}
    pending = db.execute('''SELECT shift, item_id, shared_op_id, official_seat
                            FROM trial_open_requests WHERE hall = ? AND op_id = ?''',
                         (hall, op_id)).fetchone()
    if pending is not None and dict(pending) != params:
        raise BusinessError('open_parameters_changed')
    if read_trial_item(db, hall, item_id) is not None:
        raise BusinessError('item_already_opened')
    if read_shift(db, hall, shift)['state'] != 'current':
        raise BusinessError('shift_is_not_current')
    if read_shift_trial_item(db, hall, shift) is not None:
        raise BusinessError('shift_trial_already_opened')
    receipt = read_original_receipt(db, hall, shared_op_id)
    if receipt is None:
        raise BusinessError('unknown_shared_call', 404)
    if not _shared_call_verified(db, hall, receipt):
        db.execute('''INSERT INTO trial_open_requests(hall, op_id, shift, item_id, shared_op_id,
                                                      official_seat)
                      VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(hall, op_id) DO NOTHING''',
                   (hall, op_id, shift, item_id, shared_op_id, official_seat))
        return {'status': 'pending', 'reason': 'shared_call_unverified',
                'shift': shift, 'item_id': item_id}

    shared = receipt.result()
    nonce = secrets.token_hex(8)
    tickets = {seat: encode_original(hall, {'kind': 'ticket', 'item_id': item_id, 'seat': seat,
                                            'shift': shift, 'shared': shared, 'policy': policy,
                                            'official_seat': official_seat, 'nonce': nonce})
               for seat in SEATS}
    result = {'status': 'opened', 'item_id': item_id, 'shift': shift, 'shared': shared,
              'tickets': tickets, 'policy': policy, 'official_seat': official_seat}
    db.execute('''INSERT INTO trial_items(hall, item_id, shift, open_op_id, shared_op_id,
                                          shared_snapshot, policy, official_seat, nonce,
                                          tickets_json, open_result, official_status)
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')''',
               (hall, item_id, shift, op_id, shared_op_id,
                json.dumps(shared, ensure_ascii=False), policy, official_seat, nonce,
                json.dumps(tickets, ensure_ascii=False), json.dumps(result, ensure_ascii=False)))
    return result
