from desk.storage import BusinessError


def initialize_roster(db, hall):
    if db.execute('SELECT 1 FROM shifts WHERE hall = ?', (hall,)).fetchone() is None:
        db.execute("INSERT INTO shifts(hall, shift, position, state) VALUES (?, 'S1', 1, 'current')", (hall,))


def read_current_shift(db, hall):
    row = db.execute("SELECT shift, position FROM shifts WHERE hall = ? AND state = 'current'",
                     (hall,)).fetchone()
    if row is None:
        raise BusinessError('unknown_rehearsal', 404)
    return dict(row)


def read_shift(db, hall, shift):
    row = db.execute('SELECT shift, position, state FROM shifts WHERE hall = ? AND shift = ?',
                     (hall, shift)).fetchone()
    if row is None:
        raise BusinessError('unknown_shift', 404)
    return dict(row)


def store_shift_change(db, hall, op_id, current):
    next_position = current['position'] + 1
    next_shift = f'S{next_position}'
    previous = current['shift']
    changed = db.execute("UPDATE shifts SET state = 'closed' WHERE hall = ? AND shift = ? AND state = 'current'",
                         (hall, previous))
    if changed.rowcount != 1:
        raise BusinessError('shift_is_not_current')
    db.execute("INSERT INTO shifts(hall, shift, position, state) VALUES (?, ?, ?, 'current')",
               (hall, next_shift, next_position))
    db.execute('INSERT INTO shift_changes(hall, op_id, old_shift, new_shift) VALUES (?, ?, ?, ?)',
               (hall, op_id, previous, next_shift))
    return next_shift


def mark_shift_reconciled(db, hall, shift):
    db.execute("UPDATE shifts SET state = 'reconciled' WHERE hall = ? AND shift = ? AND state = 'closed'",
               (hall, shift))
