from desk.storage import BusinessError, nonempty
from handover.roster import read_current_shift, store_shift_change


def read_switch_receipt(db, hall, op_id):
    row = db.execute('SELECT op_id, old_shift, new_shift FROM shift_changes WHERE hall = ? AND op_id = ?',
                     (hall, op_id)).fetchone()
    return {'status': 'switched', **dict(row)} if row is not None else None


def switch_shift(db, hall, shift, op_id):
    nonempty(shift, 'shift')
    nonempty(op_id, 'op_id')
    original = read_switch_receipt(db, hall, op_id)
    if original is not None:
        if original['old_shift'] != shift:
            raise BusinessError('switch_parameters_changed')
        return original
    current = read_current_shift(db, hall)
    if current['shift'] != shift:
        raise BusinessError('shift_is_not_current')
    store_shift_change(db, hall, op_id, current)
    return read_switch_receipt(db, hall, op_id)
