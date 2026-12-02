from handover.reconcile import reconcile_shift


def check_record_eligibility(db, hall, shift):
    result = reconcile_shift(db, hall, shift)
    if result['status'] == 'reconciled':
        return {'status': 'eligible', 'shift': result['shift']}
    return result
