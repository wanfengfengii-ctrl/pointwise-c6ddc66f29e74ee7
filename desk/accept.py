from desk.original_receipt import read_original_receipt, store_original_receipt
from desk.requests import CallRequest, bind_call_request
from desk.storage import BusinessError, nonempty, valid_seat
from desk.voice_log import append_voice_line
from handover.roster import read_current_shift
from joint.orders import read_joint_order
from joint.perform import perform_joint


def accept_ordinary_call(db, hall, request):
    original = read_original_receipt(db, hall, request.op_id)
    if original is not None:
        return original.result()
    if read_joint_order(db, hall, request.op_id) is not None:
        raise BusinessError('prompt_identity_already_reserved')
    shift = read_current_shift(db, hall)['shift']
    line = append_voice_line(db, hall, request.op_id, shift, request.seat, request.text)
    return store_original_receipt(db, hall, request.op_id, line).result()


def call(db, hall, seat, op_id, text=None, joint_id=None):
    valid_seat(seat)
    nonempty(op_id, 'op_id')
    if (text is None) == (joint_id is None):
        raise BusinessError('choose_text_or_joint_id', 400)
    if text is not None:
        nonempty(text, 'text')
    else:
        nonempty(joint_id, 'joint_id')
    request = bind_call_request(db, hall, CallRequest(op_id, seat, text, joint_id))
    if request.joint_id is not None:
        return perform_joint(db, hall, request)
    return accept_ordinary_call(db, hall, request)
