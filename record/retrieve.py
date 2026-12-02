from desk.original_receipt import read_original_receipt
from desk.requests import read_call_request
from desk.storage import BusinessError, nonempty
from handover.cut import read_switch_receipt
from handover.reconcile import confirm_call_result, confirm_joint_outcome, read_shift_reconciliation
from record.snapshots import read_record_request, read_signed_record


def lookup(db, hall, resource, op_id):
    nonempty(op_id, 'op_id')
    if resource == 'joint':
        return confirm_joint_outcome(db, hall, op_id)
    if resource == 'call':
        request = read_call_request(db, hall, op_id)
        if request is not None:
            if request.joint_id is not None:
                return confirm_joint_outcome(db, hall, request.joint_id)
            receipt = read_original_receipt(db, hall, op_id)
            if receipt is not None:
                return confirm_call_result(db, hall, receipt)
            return {'status': 'pending', 'reason': 'original_receipt_unavailable'}
    elif resource == 'record':
        original = read_signed_record(db, hall, op_id)
        if original is not None:
            return original
        shift = read_record_request(db, hall, op_id)
        if shift is not None:
            result = read_shift_reconciliation(db, hall, shift)
            if result['status'] == 'pending':
                return result
            return {'status': 'pending', 'shift': shift, 'reasons': [{'code': 'awaiting_signature'}]}
    elif resource == 'switch':
        original = read_switch_receipt(db, hall, op_id)
        if original is not None:
            return original
    else:
        raise BusinessError('unknown_resource', 400)
    return {'status': 'not_found', 'reason': 'unknown_original_number'}
