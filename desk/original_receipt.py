from dataclasses import dataclass

from desk.voice_log import VoiceLine, read_voice_line


@dataclass(frozen=True)
class CallReceipt:
    op_id: str
    line: VoiceLine

    def result(self):
        return {'status': 'called', 'op_id': self.op_id, 'prompt_id': self.line.prompt_id,
                'shift': self.line.shift, 'seat': self.line.seat, 'sequence': self.line.sequence,
                'text': self.line.text, 'originals': list(self.line.originals)}


def store_original_receipt(db, hall, op_id, line):
    db.execute('INSERT INTO call_receipts(hall, op_id, prompt_id) VALUES (?, ?, ?)',
               (hall, op_id, line.prompt_id))
    return CallReceipt(op_id, line)


def read_original_receipt(db, hall, op_id):
    row = db.execute('SELECT prompt_id FROM call_receipts WHERE hall = ? AND op_id = ?',
                     (hall, op_id)).fetchone()
    if row is None:
        return None
    return CallReceipt(op_id, read_voice_line(db, hall, row['prompt_id']))


def read_prompt_receipt(db, hall, prompt_id):
    row = db.execute('SELECT op_id FROM call_receipts WHERE hall = ? AND prompt_id = ?',
                     (hall, prompt_id)).fetchone()
    if row is None:
        return None
    return CallReceipt(row['op_id'], read_voice_line(db, hall, prompt_id))
