import json

from desk.storage import BusinessError, SEATS, nonempty, valid_seat
from trial.meta import read_policy
from trial.state import build_trial_view, read_seat_facts, read_trial_item
from trial.tokens import decode_original


def report_trial(db, hall, item_id, seat, op_id, terminal):
    nonempty(item_id, 'item_id')
    valid_seat(seat)
    nonempty(op_id, 'op_id')
    nonempty(terminal, 'terminal')
    item = read_trial_item(db, hall, item_id)
    if item is None:
        raise BusinessError('unknown_item', 404)
    existing = db.execute('''SELECT seat, terminal, result FROM trial_reports
                             WHERE hall = ? AND item_id = ? AND op_id = ?''',
                          (hall, item_id, op_id)).fetchone()
    if existing is not None:
        if existing['seat'] != seat or existing['terminal'] != terminal:
            raise BusinessError('report_parameters_changed')
        return json.loads(existing['result'])
    payload = decode_original(hall, terminal, 'terminal', 'terminal')
    if payload.get('item_id') != item_id:
        raise BusinessError('terminal_item_mismatch')
    if payload.get('seat') != seat:
        raise BusinessError('wrong_seat')
    if payload.get('nonce') != item['nonce']:
        raise BusinessError('terminal_not_recognized')
    single = payload.get('single')
    joint = payload.get('joint')
    if joint is not None:
        shared = json.loads(item['shared_snapshot'])
        if single is None or joint.get('originals') != [shared, single['receipt']]:
            raise BusinessError('terminal_facts_inconsistent')
    prior = read_seat_facts(db, hall, item_id, seat)
    if prior is not None and prior['terminal'] != terminal:
        raise BusinessError('seat_terminal_changed')
    result = {'status': 'verified', 'item_id': item_id, 'seat': seat, 'terminal': terminal,
              'single': single, 'joint': joint}
    if prior is None:
        db.execute('''INSERT INTO trial_seats(hall, item_id, seat, terminal, single_json, joint_json)
                      VALUES (?, ?, ?, ?, ?, ?)''',
                   (hall, item_id, seat, terminal,
                    json.dumps(single, ensure_ascii=False) if single is not None else None,
                    json.dumps(joint, ensure_ascii=False) if joint is not None else None))
        if (item['policy'] == 'designated' and item['official_status'] == 'pending'
                and seat == item['official_seat']):
            if joint is not None:
                db.execute('''UPDATE trial_items SET official_status = 'selected',
                              official_choice_seat = ?, official_receipt = ?
                              WHERE hall = ? AND item_id = ?''',
                           (seat, joint['receipt'], hall, item_id))
            else:
                db.execute('''UPDATE trial_items SET official_status = 'none'
                              WHERE hall = ? AND item_id = ?''', (hall, item_id))
    db.execute('''INSERT INTO trial_reports(hall, item_id, op_id, seat, terminal, result)
                  VALUES (?, ?, ?, ?, ?, ?)''',
               (hall, item_id, op_id, seat, terminal, json.dumps(result, ensure_ascii=False)))
    return result


def decide_trial(db, hall, item_id, op_id, seat, receipt):
    nonempty(item_id, 'item_id')
    nonempty(op_id, 'op_id')
    if (seat is None) != (receipt is None):
        raise BusinessError('decide_selection_incomplete', 400)
    if seat is not None:
        valid_seat(seat)
        nonempty(receipt, 'receipt')
    if read_policy(db, hall) != 'teacher':
        raise BusinessError('trial_policy_forbids_decide')
    item = read_trial_item(db, hall, item_id)
    if item is None:
        raise BusinessError('unknown_item', 404)
    existing = db.execute('''SELECT seat, receipt, official_json FROM trial_decisions
                             WHERE hall = ? AND item_id = ? AND op_id = ?''',
                          (hall, item_id, op_id)).fetchone()
    if existing is not None:
        if existing['seat'] != seat or existing['receipt'] != receipt:
            raise BusinessError('decide_parameters_changed')
        if existing['official_json'] is not None:
            return {'status': 'decided', 'item_id': item_id,
                    'official': json.loads(existing['official_json'])}
    else:
        db.execute('''INSERT INTO trial_decisions(hall, item_id, op_id, seat, receipt, official_json)
                      VALUES (?, ?, ?, ?, ?, NULL)''', (hall, item_id, op_id, seat, receipt))
    if item['official_status'] != 'pending':
        raise BusinessError('official_already_decided')
    if seat is None:
        missing = [name for name in SEATS if read_seat_facts(db, hall, item_id, name) is None]
        if missing:
            return {'status': 'pending',
                    'reasons': [{'code': 'trial_seat_unverified', 'seat': name} for name in missing]}
        official = {'status': 'none'}
    else:
        facts = read_seat_facts(db, hall, item_id, seat)
        if facts is None:
            return {'status': 'pending',
                    'reasons': [{'code': 'trial_seat_unverified', 'seat': seat}]}
        joint = facts['joint']
        if joint is None or joint['receipt'] != receipt:
            raise BusinessError('unknown_receipt', 404)
        official = {'status': 'selected', 'seat': seat, 'receipt': receipt}
    db.execute('''UPDATE trial_decisions SET official_json = ?
                  WHERE hall = ? AND item_id = ? AND op_id = ?''',
               (json.dumps(official, ensure_ascii=False), hall, item_id, op_id))
    db.execute('''UPDATE trial_items SET official_status = ?, official_choice_seat = ?,
                  official_receipt = ? WHERE hall = ? AND item_id = ?''',
               (official['status'], official.get('seat'), official.get('receipt'), hall, item_id))
    return {'status': 'decided', 'item_id': item_id, 'official': official}


def trial_status(db, hall, item_id):
    nonempty(item_id, 'item_id')
    item = read_trial_item(db, hall, item_id)
    if item is None:
        raise BusinessError('unknown_item', 404)
    return {'status': 'listed', 'trial': build_trial_view(db, hall, item)}
