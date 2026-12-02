from tests.support import RehearsalCase


class JointTests(RehearsalCase):
    def test_t3_actual_sources(self):
        self.call('A', '甲', text=' 第一行 ')
        self.call('B', '乙', text='第二行\n下句')
        opening = self.open_joint(originals=['B', 'A'])
        first = self.call('D', '乙', joint_id='J')
        self.assertEqual(first, {'status': 'called', 'op_id': 'D', 'prompt_id': 'J', 'shift': 'S1',
                                 'seat': '乙', 'sequence': 2, 'text': '第二行\n下句\n 第一行 ',
                                 'originals': ['B', 'A']})
        self.assertEqual(self.open_joint(originals=['B', 'A']), opening)
        self.assertEqual(self.call('second-delivery', '乙', joint_id='J'), first)
        self.assertEqual(self.lookup('called', 'call', 'second-delivery'), first)
        self.assertEqual(self.lookup('called', 'joint', 'J'), first)
        self.status('rejected', 'open_joint', seat='乙', op_id='J', originals=['A', 'B'])
        self.status('rejected', 'call', seat='甲', op_id='wrong-seat', joint_id='J')
        self.status('rejected', 'call', seat='甲', op_id='J', text='另一个提示')
        self.status('rejected', 'open_joint', seat='乙', op_id='B', originals=['A', 'J'])

    def test_t3_missing_source(self):
        self.call('A', '甲', text='灯亮了')
        pending = self.status('pending', 'open_joint', seat='乙', op_id='J', originals=['A', 'B'])
        self.assertEqual(pending['reason'], 'originals_unverified')
        self.status('pending', 'call', seat='乙', op_id='D', joint_id='J')
        self.status('pending', 'settle_joint', joint_id='J')
        self.reopen()
        self.lookup('pending', 'call', 'D')
        self.lookup('not_found', 'joint', 'absent')
        self.status('rejected', 'open_joint', seat='乙', op_id='J', originals=['B', 'A'])
        self.call('B', '乙', text='请入场')
        self.open_joint()
        self.assertEqual(self.call('D', '乙', joint_id='J')['sequence'], 2)

    def test_t4_same_text_cross_shift(self):
        a, _ = self.parents()
        self.open_joint()
        self.cut()
        n = self.call('N', '乙', text='灯亮了')
        self.assertEqual((a['text'], n['text']), ('灯亮了', '灯亮了'))
        self.assertEqual((a['prompt_id'], a['shift'], n['prompt_id'], n['shift']), ('A', 'S1', 'N', 'S2'))
        cross = self.status('rejected', 'open_joint', seat='乙', op_id='cross', originals=['A', 'N'])
        self.assertEqual(cross['reason'], 'sources_from_different_shifts')
        self.lookup('not_found', 'joint', 'cross')
        self.status('rejected', 'open_joint', seat='乙', op_id='same-original', originals=['N', 'N'])
        closed = self.status('rejected', 'open_joint', seat='乙', op_id='too-late', originals=['A', 'B'])
        self.assertEqual(closed['reason'], 'source_shift_closed_to_new_joints')
        j = self.call('D', '乙', joint_id='J')
        self.assertEqual((j['shift'], j['originals']), ('S1', ['A', 'B']))
        self.assertEqual([line['prompt_id'] for line in self.issue()['lines']['乙']], ['B', 'J'])

    def test_t7_late_delivery(self):
        self.parents()
        self.open_joint()
        delivery = {'seat': '乙', 'op_id': 'delayed', 'joint_id': 'J'}
        self.cut()
        uncalled = self.status('uncalled', 'settle_joint', joint_id='J')
        self.assertEqual(uncalled, {'status': 'uncalled', 'joint_id': 'J', 'seat': '乙',
                                    'shift': 'S1', 'originals': ['A', 'B']})
        self.status('uncalled', 'report', resource='joint', op_id='J')
        signed = self.issue()
        self.reopen()
        self.assertEqual(self.status('uncalled', 'call', **delivery), uncalled)
        self.assertEqual(self.lookup('uncalled', 'call', 'delayed'), uncalled)
        self.assertEqual(self.lookup('uncalled', 'joint', 'J'), uncalled)
        self.assertEqual(self.status('uncalled', 'settle_joint', joint_id='J'), uncalled)
        self.status('rejected', 'call', seat='乙', op_id='delayed', text='改成普通提示')
        self.assertEqual(self.call('N', '乙', text='下一班')['sequence'], 2)
        self.assertEqual(self.issue(), signed)
        self.assertEqual([row['prompt_id'] for row in signed['lines']['乙']], ['B'])
