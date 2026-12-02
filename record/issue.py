from desk.storage import BusinessError, nonempty
from record.eligibility import check_record_eligibility
from record.lines import build_record_lines
from record.snapshots import (RecordSnapshot, bind_record_request, read_record_request,
                              read_shift_record, read_signed_record, store_signed_record)
from trial.state import build_trial_view, read_shift_trial_item


def issue_record(db, hall, shift, op_id):
    nonempty(shift, 'shift')
    nonempty(op_id, 'op_id')
    previous_shift = read_record_request(db, hall, op_id)
    if previous_shift is not None and shift != previous_shift:
        raise BusinessError('record_parameters_changed')
    original = read_signed_record(db, hall, op_id)
    if original is not None:
        return original
    if read_shift_record(db, hall, shift) is not None:
        raise BusinessError('shift_already_signed')
    eligibility = check_record_eligibility(db, hall, shift)
    bind_record_request(db, hall, op_id, shift)
    if eligibility['status'] == 'pending':
        return eligibility
    lines = build_record_lines(db, hall, eligibility['shift'])
    trial = None
    item = read_shift_trial_item(db, hall, eligibility['shift'])
    if item is not None:
        trial = build_trial_view(db, hall, item)
    return store_signed_record(db, hall, RecordSnapshot(shift, op_id, lines, trial))
