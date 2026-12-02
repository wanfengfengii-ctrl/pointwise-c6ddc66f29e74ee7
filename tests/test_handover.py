from tests.support import RehearsalCase


class HandoverTests(RehearsalCase):
    def test_t5_old_joint_new_call(self):
        _, b = self.parents(report_b=False)
        self.open_joint()
        self.cut()
        first = self.issue('pending')
        self.assertCountEqual(first['reasons'], [{'code': 'call_result_unverified', 'op_id': 'B'},
                                                {'code': 'joint_can_call', 'op_id': 'J'}])
        self.assertNotIn('receipt', first)
        self.assertNotIn('lines', first)
        self.assertEqual(self.lookup('called', 'call', 'B'), b)
        self.assertEqual(self.issue('pending')['reasons'], [{'code': 'joint_can_call', 'op_id': 'J'}])
        self.lookup('pending', 'record', 'R1')
        self.issue('rejected', shift='S2')
        n = self.call('N', '乙', text='灯亮了')
        self.assertEqual((n['shift'], n['sequence']), ('S2', 2))
        j = self.call('D', '乙', joint_id='J')
        self.assertEqual((j['shift'], j['sequence'], j['originals']), ('S1', 3, ['A', 'B']))
        old = self.issue()
        self.assertEqual(old['lines'], {
            '甲': [{'prompt_id': 'A', 'sequence': 1, 'text': '灯亮了', 'originals': []}],
            '乙': [{'prompt_id': 'B', 'sequence': 1, 'text': '请入场', 'originals': []},
                  {'prompt_id': 'J', 'sequence': 3, 'text': '灯亮了\n请入场', 'originals': ['A', 'B']}]})
        self.cut(shift='S2', op_id='cut-2')
        new = self.issue(shift='S2', op_id='R2')
        self.assertEqual(new['lines'], {'甲': [], '乙': [
            {'prompt_id': 'N', 'sequence': 2, 'text': '灯亮了', 'originals': []}]})

    def test_t5_uncalled_branch(self):
        self.parents()
        self.open_joint()
        self.cut()
        self.issue('pending')
        self.status('uncalled', 'settle_joint', joint_id='J')
        self.assertEqual(self.issue('pending')['reasons'], [{'code': 'joint_result_unverified', 'op_id': 'J'}])
        self.lookup('uncalled', 'joint', 'J')
        self.assertEqual({seat: [line['prompt_id'] for line in lines]
                          for seat, lines in self.issue()['lines'].items()}, {'甲': ['A'], '乙': ['B']})

    def test_t5_cut_identity(self):
        self.issue('pending')
        self.assertEqual(self.lookup('pending', 'record', 'R1')['reasons'], [{'code': 'shift_still_current'}])
        receipt = self.cut()
        self.assertEqual(receipt, {'status': 'switched', 'old_shift': 'S1', 'new_shift': 'S2', 'op_id': 'cut-1'})
        self.reopen()
        self.assertEqual(self.cut(), receipt)
        self.status('rejected', 'switch_shift', shift='S2', op_id='cut-1')
        self.status('rejected', 'switch_shift', shift='S1', op_id='fresh')
        self.status('not_found', 'switch_shift', hall='别馆', shift='S2', op_id='other-hall')
        self.lookup('not_found', 'switch', 'fresh')
        self.assertEqual(self.status('current', 'current_shift')['shift'], 'S2')
        self.assertEqual(self.issue()['lines'], {'甲': [], '乙': []})

    def test_t6_unconfirmed_commit_and_reopen_receipt(self):
        self.parents()
        self.open_joint()
        self.cut()
        sent = self.call('D', '乙', report=False, joint_id='J')
        self.reopen()
        waiting = self.issue('pending')
        self.assertEqual(waiting['reasons'], [{'code': 'joint_result_unverified', 'op_id': 'J'}])
        self.assertNotIn('receipt', waiting)
        self.assertEqual(self.status('called', 'settle_joint', joint_id='J'), sent)
        self.assertEqual(self.issue('pending'), waiting)
        replay = self.call('D', '乙', report=False, joint_id='J')
        self.assertEqual(replay, sent)
        self.assertEqual((replay['shift'], replay['sequence'], replay['originals']), ('S1', 2, ['A', 'B']))
        self.assertEqual(self.lookup('called', 'joint', 'J'), sent)
        self.assertEqual(self.lookup('called', 'call', 'D'), sent)
        self.status('rejected', 'call', seat='乙', op_id='D', text='异参')
        self.assertEqual((self.call('N', '乙', text='独立叫词')['sequence']), 3)
        rows = self.issue()['lines']['乙']
        self.assertEqual([(row['prompt_id'], row['sequence']) for row in rows], [('B', 1), ('J', 2)])
        self.assertEqual(rows[1]['originals'], ['A', 'B'])
