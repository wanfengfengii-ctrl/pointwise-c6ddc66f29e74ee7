from dataclasses import dataclass


@dataclass(frozen=True)
class JointOrder:
    joint_id: str
    seat: str
    first_source: str
    second_source: str
    shift: str | None
    state: str
    terminal_op: str | None

    @property
    def originals(self):
        return (self.first_source, self.second_source)

    def result(self, status):
        return {'status': status, 'joint_id': self.joint_id, 'seat': self.seat,
                'shift': self.shift, 'originals': list(self.originals)}


def create_joint_order(db, hall, joint_id, seat, originals):
    first, second = originals
    db.execute('''INSERT INTO joint_orders(hall, joint_id, seat, first_source, second_source, state)
                  VALUES (?, ?, ?, ?, ?, 'waiting')''', (hall, joint_id, seat, first, second))
    return JointOrder(joint_id, seat, first, second, None, 'waiting', None)


def read_joint_order(db, hall, joint_id):
    row = db.execute('''SELECT joint_id, seat, first_source, second_source, shift, state, terminal_op
                        FROM joint_orders WHERE hall = ? AND joint_id = ?''', (hall, joint_id)).fetchone()
    return JointOrder(**dict(row)) if row is not None else None


def transition_joint_order(db, hall, order, state, *, shift, terminal_op=None):
    updated = db.execute('''UPDATE joint_orders SET state = ?, shift = ?, terminal_op = ?
                            WHERE hall = ? AND joint_id = ? AND state = ?''',
                         (state, shift, terminal_op, hall, order.joint_id, order.state))
    if updated.rowcount != 1:
        raise RuntimeError('joint transition lost its expected state')
    return read_joint_order(db, hall, order.joint_id)
