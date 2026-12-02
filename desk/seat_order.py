def allocate_seat_sequence(db, hall, seat):
    db.execute('''INSERT INTO seat_sequences(hall, seat, value) VALUES (?, ?, 1)
                  ON CONFLICT(hall, seat) DO UPDATE SET value = value + 1''', (hall, seat))
    return db.execute('SELECT value FROM seat_sequences WHERE hall = ? AND seat = ?',
                      (hall, seat)).fetchone()['value']
