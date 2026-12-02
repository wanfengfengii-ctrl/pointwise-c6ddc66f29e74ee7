import json
from dataclasses import dataclass


@dataclass(frozen=True)
class RecordSnapshot:
    shift: str
    op_id: str
    lines: dict
    trial: dict | None = None

    def result(self):
        result = {'status': 'signed', 'shift': self.shift, 'lines': self.lines,
                  'receipt': {'op_id': self.op_id, 'shift': self.shift}}
        if self.trial is not None:
            result['trial'] = self.trial
        return result


def store_signed_record(db, hall, snapshot):
    result = snapshot.result()
    db.execute('INSERT INTO signed_records(hall, op_id, shift, snapshot) VALUES (?, ?, ?, ?)',
               (hall, snapshot.op_id, snapshot.shift, json.dumps(result, ensure_ascii=False)))
    return result


def read_signed_record(db, hall, op_id):
    row = db.execute('SELECT snapshot FROM signed_records WHERE hall = ? AND op_id = ?',
                     (hall, op_id)).fetchone()
    return json.loads(row['snapshot']) if row is not None else None


def read_shift_record(db, hall, shift):
    row = db.execute('SELECT snapshot FROM signed_records WHERE hall = ? AND shift = ?',
                     (hall, shift)).fetchone()
    return json.loads(row['snapshot']) if row is not None else None


def read_record_request(db, hall, op_id):
    row = db.execute('SELECT shift FROM record_requests WHERE hall = ? AND op_id = ?',
                     (hall, op_id)).fetchone()
    return row['shift'] if row is not None else None


def bind_record_request(db, hall, op_id, shift):
    db.execute('''INSERT INTO record_requests(hall, op_id, shift) VALUES (?, ?, ?)
                  ON CONFLICT(hall, op_id) DO NOTHING''', (hall, op_id, shift))
