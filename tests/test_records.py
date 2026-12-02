from tests.support import RehearsalCase


class RecordTests(RehearsalCase):
    def test_t8_frozen_snapshot(self):
        self.parents()
        self.open_joint(originals=['B', 'A'])
        self.call('D', '乙', joint_id='J')
        self.cut()
        first = self.issue()
        self.assertEqual(first['receipt'], {'op_id': 'R1', 'shift': 'S1'})
        self.assertEqual(first['lines']['乙'][1], {'prompt_id': 'J', 'sequence': 2,
                                                  'text': '请入场\n灯亮了', 'originals': ['B', 'A']})
        self.issue('rejected', op_id='duplicate')
        self.lookup('not_found', 'record', 'duplicate')
        self.call('N', '乙', text='下一班的原文')
        self.reopen()
        self.assertEqual(self.lookup('signed', 'record', 'R1'), first)
        self.assertEqual(self.issue(), first)
        self.issue('rejected', shift='S2')
        self.cut('S2', 'cut-2')
        self.issue(shift='S2', op_id='R2')
        self.assertEqual(self.lookup('signed', 'record', 'R1'), first)

    def test_t8_numeric_order(self):
        ids = ['m', 'z', 'b', 'j', 'g', 'a', 'r', 'y', 'c', 'h', 'f']
        for index, op_id in enumerate(ids, 1):
            self.call(op_id, '甲', text=f'第 {index} 个提示')
        self.cut()
        first = self.issue()
        expected = [{'prompt_id': op_id, 'sequence': index, 'text': f'第 {index} 个提示', 'originals': []}
                    for index, op_id in enumerate(ids, 1)]
        self.assertEqual(first['lines'], {'甲': expected, '乙': []})
        self.reopen()
        self.assertEqual(self.lookup('signed', 'record', 'R1'), first)
