from dataclasses import asdict

from desk.original_receipt import read_original_receipt
from handover.pending import pending_reasons
from handover.roster import mark_shift_reconciled, read_shift
from joint.orders import read_joint_order
from joint.settle import read_joint_outcome
from trial.state import trial_pending_reasons


def _verify(db, hall, prompt_id, shift, outcome, receipt_op):
    db.execute('''INSERT INTO verified_results(hall, prompt_id, shift, outcome, receipt_op)
                  VALUES (?, ?, ?, ?, ?) ON CONFLICT(hall, prompt_id) DO NOTHING''',
               (hall, prompt_id, shift, outcome, receipt_op))


def confirm_call_result(db, hall, receipt):
    line = receipt.line
    if line.originals:
        return confirm_joint_outcome(db, hall, line.prompt_id)
    _verify(db, hall, line.prompt_id, line.shift, 'called', receipt.op_id)
    return receipt.result()


def confirm_joint_outcome(db, hall, joint_id):
    order = read_joint_order(db, hall, joint_id)
    if order is None:
        return {'status': 'not_found', 'reason': 'unknown_joint'}
    result = read_joint_outcome(db, hall, order)
    if result['status'] == 'pending':
        return result
    if result['status'] == 'called':
        receipt = read_original_receipt(db, hall, order.terminal_op)
        line = receipt.line
        if (line.prompt_id, line.shift, line.seat, line.originals) != (
                order.joint_id, order.shift, order.seat, order.originals):
            return {**order.result('pending'), 'reason': 'joint_receipt_mismatch'}
    _verify(db, hall, order.joint_id, order.shift, order.state, order.terminal_op)
    return result


def read_shift_reconciliation(db, hall, shift):
    target = read_shift(db, hall, shift)
    if target['state'] == 'current':
        return {'status': 'pending', 'shift': shift, 'reasons': [{'code': 'shift_still_current'}]}
    reasons = [asdict(reason) for reason in pending_reasons(db, hall, shift)]
    reasons.extend(trial_pending_reasons(db, hall, shift))
    if reasons:
        return {'status': 'pending', 'shift': shift, 'reasons': reasons}
    return {'status': 'reconciled', 'shift': shift}


def reconcile_shift(db, hall, shift):
    result = read_shift_reconciliation(db, hall, shift)
    if result['status'] == 'reconciled':
        mark_shift_reconciled(db, hall, shift)
    return result
