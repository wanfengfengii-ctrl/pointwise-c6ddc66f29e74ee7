from desk.requests import read_call_request
from desk.storage import BusinessError, nonempty, valid_seat
from handover.roster import read_current_shift
from joint.orders import create_joint_order, read_joint_order, transition_joint_order
from joint.parents import resolve_parents


def open_joint(db, hall, seat, op_id, originals):
    valid_seat(seat)
    nonempty(op_id, 'op_id')
    if not isinstance(originals, list) or len(originals) != 2:
        raise BusinessError('two_originals_required', 400)
    originals = tuple(nonempty(prompt_id, 'originals') for prompt_id in originals)
    if originals[0] == originals[1] or op_id in originals:
        raise BusinessError('distinct_originals_required')

    order = read_joint_order(db, hall, op_id)
    if order is not None:
        if (order.seat, order.originals) != (seat, originals):
            raise BusinessError('joint_parameters_changed')
        if order.state != 'waiting':
            return order.result('opened')
    else:
        other = read_call_request(db, hall, op_id)
        if other is not None and other.joint_id is None:
            raise BusinessError('prompt_identity_already_reserved')
        order = create_joint_order(db, hall, op_id, seat, originals)

    parents = resolve_parents(db, hall, originals)
    if parents is None:
        return {**order.result('pending'), 'reason': 'originals_unverified'}
    if parents.shift != read_current_shift(db, hall)['shift']:
        raise BusinessError('source_shift_closed_to_new_joints')
    order = transition_joint_order(db, hall, order, 'open', shift=parents.shift)
    return order.result('opened')
