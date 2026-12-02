from dataclasses import dataclass

from desk.storage import BusinessError


@dataclass(frozen=True)
class CallRequest:
    op_id: str
    seat: str
    text: str | None
    joint_id: str | None


def read_call_request(db, hall, op_id):
    row = db.execute('''SELECT op_id, seat, text, joint_id FROM call_requests
                        WHERE hall = ? AND op_id = ?''', (hall, op_id)).fetchone()
    return CallRequest(**dict(row)) if row is not None else None


def bind_call_request(db, hall, request):
    existing = read_call_request(db, hall, request.op_id)
    if existing is not None:
        if request != existing:
            raise BusinessError('call_parameters_changed')
        return existing
    db.execute('''INSERT INTO call_requests(hall, op_id, seat, text, joint_id)
                  VALUES (?, ?, ?, ?, ?)''',
               (hall, request.op_id, request.seat, request.text, request.joint_id))
    return request
