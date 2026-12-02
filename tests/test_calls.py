import json

from tests.support import RehearsalCase


class CallTests(RehearsalCase):
    def card(self, seat, prompt_id, text):
        return self.status('issued', 'issue_card', section_id='opening', seat=seat,
                           prompt_id=prompt_id, text=text)

    def test_t1_two_seats_and_seat_sequence(self):
        self.card('甲', 'lamp', '灯亮了')
        self.card('乙', 'entrance', '请入场')
        a_card = self.status('issued', 'read_card', seat='甲', prompt_id='lamp')
        b_card = self.status('issued', 'read_card', seat='乙', prompt_id='entrance')
        a = self.call('A', '甲', text=a_card['text'])
        b = self.call('B', '乙', text=b_card['text'])
        c = self.call('C', '甲', text=a_card['text'])
        self.assertEqual([(item['prompt_id'], item['shift'], item['seat'], item['sequence'], item['text'])
                          for item in (a, b, c)],
                         [('A', 'S1', '甲', 1, '灯亮了'), ('B', 'S1', '乙', 1, '请入场'),
                          ('C', 'S1', '甲', 2, '灯亮了')])
        for key, receipt in zip(('A', 'B', 'C'), (a, b, c)):
            self.assertEqual(self.lookup('called', 'call', key), receipt)

    def test_t1_card_scope(self):
        card = self.card('甲', 'lamp', ' 灯亮了 ')
        self.card('乙', 'entrance', '请入场')
        self.status('not_found', 'read_card', seat='乙', prompt_id='lamp')
        self.assertEqual([item['prompt_id'] for item in self.status('listed', 'list_seat_cards', seat='乙')['cards']],
                         ['entrance'])
        for invalid in ({'section_id': 'absent'}, {'seat': '丙'}, {'text': ' '}, {'prompt_id': 'lamp'}):
            with self.subTest(invalid=invalid):
                params = dict(section_id='opening', seat='甲', prompt_id='new-card', text='其他文字')
                params.update(invalid)
                self.status('rejected', 'issue_card', **params)
        self.assertEqual(self.status('issued', 'read_card', seat='甲', prompt_id='lamp'), card)

    def test_t1_seed_reopen(self):
        self.assertEqual(self.status('registered', 'read_section', section_id='opening')['text'], '灯亮了。请入场。')
        original = self.card('甲', 'lamp', '灯亮了')
        self.status('registered', 'register_section', section_id='opening', text='指导员改过的原稿')
        self.status('registered', 'register_section', section_id='entracte', text='第二段')
        call = self.call('A', '甲', text=original['text'])
        cut = self.cut()
        signed = self.issue()
        changed = self.directory / 'changed-seed.json'
        changed.write_text(json.dumps({'hall': '石桥', 'sections': [
            {'section_id': 'opening', 'text': '后来的种子原稿'}, {'section_id': 'new', 'text': '新增种子'}
        ]}), encoding='utf-8')
        self.reopen(changed)
        self.assertEqual(self.status('registered', 'read_section', section_id='opening')['text'], '指导员改过的原稿')
        self.assertEqual(self.status('registered', 'read_section', section_id='entracte')['text'], '第二段')
        self.status('not_found', 'read_section', section_id='new')
        self.assertEqual(self.status('issued', 'read_card', seat='甲', prompt_id='lamp'), original)
        self.assertEqual(self.status('current', 'current_shift')['shift'], 'S2')
        self.assertEqual(self.lookup('called', 'call', 'A'), call)
        self.assertEqual(self.lookup('switched', 'switch', 'cut-1'), cut)
        self.assertEqual(self.lookup('signed', 'record', 'R1'), signed)

    def test_t2_same_input_and_changed_text(self):
        a = self.call('A', '甲', text=' 灯亮了 ')
        self.reopen()
        self.assertEqual(self.call('A', '甲', text=' 灯亮了 '), a)
        self.status('rejected', 'call', seat='甲', op_id='A', text='灯灭了')
        self.status('rejected', 'call', seat='乙', op_id='A', text=' 灯亮了 ')
        self.status('rejected', 'call', seat='甲', op_id='A', joint_id='J')
        self.assertEqual(self.lookup('called', 'call', 'A'), a)
        self.assertEqual(self.call('C', '甲', text='灯灭了')['sequence'], 2)
        self.cut()
        self.assertEqual(self.issue()['lines'], {'甲': [
            {'prompt_id': 'A', 'sequence': 1, 'text': ' 灯亮了 ', 'originals': []},
            {'prompt_id': 'C', 'sequence': 2, 'text': '灯灭了', 'originals': []}], '乙': []})
