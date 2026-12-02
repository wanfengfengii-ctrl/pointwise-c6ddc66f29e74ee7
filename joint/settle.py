from desk.original_receipt import read_original_receipt
from desk.storage import BusinessError, nonempty
from joint.orders import read_joint_order, transition_joint_order


def read_joint_outcome(db, hall, order):
    if order.state == 'uncalled':
        return order.result('uncalled')
    if order.state == 'called':
        receipt = read_original_receipt(db, hall, order.terminal_op)
        if receipt is not None:
            return receipt.result()
        return {**order.result('pending'), 'reason': 'original_receipt_unavailable'}
    reason = 'originals_unverified' if order.state == 'waiting' else 'joint_can_call'
    return {**order.result('pending'), 'reason': reason}


def settle_joint(db, hall, joint_id):
    nonempty(joint_id, 'joint_id')
    order = read_joint_order(db, hall, joint_id)
    if order is None:
        raise BusinessError('unknown_joint', 404)
    if order.state == 'open':
        # This write shares the transaction boundary with the first actual call.
        order = transition_joint_order(db, hall, order, 'uncalled', shift=order.shift)
    return read_joint_outcome(db, hall, order)
