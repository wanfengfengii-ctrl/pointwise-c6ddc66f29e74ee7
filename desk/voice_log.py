from dataclasses import dataclass

from desk.seat_order import allocate_seat_sequence


@dataclass(frozen=True)
class VoiceLine:
    prompt_id: str
    shift: str
    seat: str
    sequence: int
    text: str
    originals: tuple[str, ...]


def _from_row(row):
    originals = ()
    if row['first_source'] is not None:
        originals = (row['first_source'], row['second_source'])
    return VoiceLine(row['prompt_id'], row['shift'], row['seat'], row['sequence'], row['text'], originals)


def append_voice_line(db, hall, prompt_id, shift, seat, text, originals=()):
    first, second = originals if originals else (None, None)
    sequence = allocate_seat_sequence(db, hall, seat)
    db.execute('''INSERT INTO voice_lines(hall, prompt_id, shift, seat, sequence, text,
                                           first_source, second_source)
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
               (hall, prompt_id, shift, seat, sequence, text, first, second))
    return VoiceLine(prompt_id, shift, seat, sequence, text, originals)


def read_voice_line(db, hall, prompt_id):
    row = db.execute('SELECT * FROM voice_lines WHERE hall = ? AND prompt_id = ?',
                     (hall, prompt_id)).fetchone()
    return _from_row(row) if row is not None else None


def read_shift_voice_lines(db, hall, shift, *, confirmed_only=False):
    rows = db.execute('''SELECT line.* FROM voice_lines AS line
                         WHERE line.hall = ? AND line.shift = ? AND (? = 0 OR EXISTS (
                             SELECT 1 FROM verified_results AS result
                             WHERE result.hall = line.hall AND result.prompt_id = line.prompt_id
                               AND result.shift = line.shift AND result.outcome = 'called'
                         )) ORDER BY line.seat, line.sequence''', (hall, shift, confirmed_only))
    return [_from_row(row) for row in rows]
