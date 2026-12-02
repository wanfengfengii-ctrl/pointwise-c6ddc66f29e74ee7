from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class PendingReason:
    code: str
    op_id: str


def pending_reasons(db, hall, shift):
    joint_rows = db.execute('''
        SELECT o.joint_id, o.state FROM joint_orders AS o
        LEFT JOIN verified_results AS v ON v.hall = o.hall AND v.prompt_id = o.joint_id
            AND v.shift = o.shift AND v.outcome = o.state AND v.receipt_op IS o.terminal_op
        WHERE o.hall = ? AND o.shift = ? AND (o.state = 'open' OR v.prompt_id IS NULL)
    ''', (hall, shift))
    reasons = [PendingReason('joint_can_call' if row['state'] == 'open' else 'joint_result_unverified',
                             row['joint_id']) for row in joint_rows]
    call_rows = db.execute('''
        SELECT line.prompt_id FROM voice_lines AS line
        LEFT JOIN call_receipts AS receipt ON receipt.hall = line.hall AND receipt.prompt_id = line.prompt_id
        LEFT JOIN verified_results AS v ON v.hall = line.hall AND v.prompt_id = line.prompt_id
            AND v.shift = line.shift AND v.outcome = 'called' AND v.receipt_op = receipt.op_id
        WHERE line.hall = ? AND line.shift = ? AND line.first_source IS NULL AND v.prompt_id IS NULL
    ''', (hall, shift))
    reasons.extend(PendingReason('call_result_unverified', row['prompt_id']) for row in call_rows)
    return sorted(reasons)
