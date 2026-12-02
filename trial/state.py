import json

from desk.storage import SEATS


def read_trial_item(db, hall, item_id):
    row = db.execute('SELECT * FROM trial_items WHERE hall = ? AND item_id = ?',
                     (hall, item_id)).fetchone()
    return dict(row) if row is not None else None


def read_shift_trial_item(db, hall, shift):
    row = db.execute('SELECT * FROM trial_items WHERE hall = ? AND shift = ?',
                     (hall, shift)).fetchone()
    return dict(row) if row is not None else None


def read_open_item_by_op(db, hall, op_id):
    row = db.execute('SELECT * FROM trial_items WHERE hall = ? AND open_op_id = ?',
                     (hall, op_id)).fetchone()
    return dict(row) if row is not None else None


def read_seat_facts(db, hall, item_id, seat):
    row = db.execute('''SELECT terminal, single_json, joint_json FROM trial_seats
                        WHERE hall = ? AND item_id = ? AND seat = ?''',
                     (hall, item_id, seat)).fetchone()
    if row is None:
        return None
    return {'terminal': row['terminal'],
            'single': json.loads(row['single_json']) if row['single_json'] is not None else None,
            'joint': json.loads(row['joint_json']) if row['joint_json'] is not None else None}


def official_view(item):
    if item['official_status'] == 'selected':
        return {'status': 'selected', 'seat': item['official_choice_seat'],
                'receipt': item['official_receipt']}
    return {'status': item['official_status']}


def build_trial_view(db, hall, item):
    return {'item_id': item['item_id'], 'shared': json.loads(item['shared_snapshot']),
            'seats': {seat: read_seat_facts(db, hall, item['item_id'], seat) for seat in SEATS},
            'official': official_view(item)}


def trial_pending_reasons(db, hall, shift):
    item = read_shift_trial_item(db, hall, shift)
    if item is None:
        return []
    reasons = [{'code': 'trial_seat_unverified', 'seat': seat} for seat in SEATS
               if read_seat_facts(db, hall, item['item_id'], seat) is None]
    if item['official_status'] == 'pending':
        reasons.append({'code': 'trial_official_unresolved'})
    return reasons
