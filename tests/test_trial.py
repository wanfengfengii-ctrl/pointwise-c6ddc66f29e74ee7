from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from desk.http_service import request_json, running_server
from desk.storage import SEATS

ITEM = 'entrance'


class TrialCase(unittest.TestCase):
    policy = None

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.services = {}
        self.ports = {}
        for role in ('record', *SEATS):
            self.start(role)
        self.addCleanup(self.stop_all)

    def start(self, role):
        service = running_server(self.directory / f'{role}.sqlite', role=role, policy=self.policy)
        self.ports[role] = service.__enter__()
        self.services[role] = service

    def stop(self, role):
        service = self.services.pop(role)
        service.__exit__(None, None, None)
        self.ports.pop(role)

    def stop_all(self):
        for role in list(self.services):
            self.stop(role)

    def restart(self, role):
        self.stop(role)
        self.start(role)

    def req(self, role, path, **values):
        return request_json(self.ports[role], '/' + path, **values)

    def status(self, role, expected, path, **values):
        result = self.req(role, path, **values)
        self.assertEqual(result['status'], expected, result)
        return result

    def shared_call(self):
        original = self.status('record', 'called', 'call', seat='甲', op_id='U', text='开场')
        self.assertEqual(self.status('record', 'called', 'report', resource='call', op_id='U'),
                         original)
        return original

    def open(self, **overrides):
        opening = {'shift': 'S1', 'item_id': ITEM, 'op_id': 'open', 'shared_op_id': 'U'}
        opening.update(overrides)
        return self.status('record', 'opened', 'trial/open', **opening)

    def install_all(self, opened):
        for seat in SEATS:
            self.status(seat, 'installed', 'trial/install', seat=seat, op_id='install',
                        ticket=opened['tickets'][seat])

    def singles(self):
        return {seat: self.status(seat, 'called', 'trial/single', seat=seat, item_id=ITEM,
                                  op_id='X', text=text)
                for seat, text in (('甲', '北门'), ('乙', '南门'))}

    def joints(self, shared, singles):
        return {seat: self.status(seat, 'called', 'trial/joint', seat=seat, item_id=ITEM, op_id='J',
                                  originals=[shared, singles[seat]['receipt']])
                for seat in SEATS}

    def report_all(self, terminals):
        for seat, op_id in (('甲', 'send-left'), ('乙', 'send-right')):
            self.status('record', 'verified', 'trial/report', item_id=ITEM, seat=seat, op_id=op_id,
                        terminal=terminals[seat])


class DesignatedTrialTests(TrialCase):
    policy = 'designated'

    def test_policy_announced(self):
        self.assertEqual(self.status('record', 'announced', 'trial/policy')['policy'], 'designated')

    def test_full_flow(self):
        shared = self.shared_call()
        opened = self.open(official_seat='乙')
        self.assertEqual(opened['shared'], shared)
        self.install_all(opened)
        self.stop('record')  # 场记停机后两席独立办理
        singles = self.singles()
        self.assertNotEqual(singles['甲']['receipt'], singles['乙']['receipt'])
        # 对席同号原执不能充作本席用据
        self.status('乙', 'rejected', 'trial/joint', seat='乙', item_id=ITEM, op_id='wrong-source',
                    originals=[shared, singles['甲']['receipt']])
        joints = self.joints(shared, singles)
        for seat, text in (('甲', '开场\n北门'), ('乙', '开场\n南门')):
            self.assertEqual(joints[seat]['text'], text)
        self.assertFalse(joints['甲']['official'])
        self.assertTrue(joints['乙']['official'])
        # 重开后同号同参复领，改参拒绝
        self.restart('乙')
        self.assertEqual(self.status('乙', 'called', 'trial/joint', seat='乙', item_id=ITEM,
                                     op_id='J', originals=[shared, singles['乙']['receipt']]),
                         joints['乙'])
        self.assertEqual(self.status('乙', 'called', 'trial/receipt', seat='乙', item_id=ITEM,
                                     op_id='J'), joints['乙'])
        self.status('乙', 'rejected', 'trial/joint', seat='乙', item_id=ITEM, op_id='J',
                    originals=[shared, singles['甲']['receipt']])
        self.start('record')
        self.assertEqual(self.open(official_seat='乙'), opened)
        self.status('record', 'switched', 'switch_shift', shift='S1', op_id='cut')
        # 串席终局不能核收
        self.status('record', 'rejected', 'trial/report', item_id=ITEM, seat='甲',
                    op_id='wrong-seat', terminal=joints['乙']['terminal'])
        self.status('record', 'verified', 'trial/report', item_id=ITEM, seat='甲',
                    op_id='send-left', terminal=joints['甲']['terminal'])
        view = self.status('record', 'listed', 'trial/status', item_id=ITEM)['trial']
        self.assertIsNone(view['seats']['乙'])
        self.assertEqual(view['official'], {'status': 'pending'})
        waiting = self.status('record', 'pending', 'issue_record', shift='S1', op_id='record-1')
        self.assertIn({'code': 'trial_seat_unverified', 'seat': '乙'}, waiting['reasons'])
        self.assertIn({'code': 'trial_official_unresolved'}, waiting['reasons'])
        self.assertEqual(self.status('record', 'listed', 'trial/status', item_id=ITEM)['trial'],
                         view)
        self.status('record', 'verified', 'trial/report', item_id=ITEM, seat='乙',
                    op_id='send-right', terminal=joints['乙']['terminal'])
        signed = self.status('record', 'signed', 'issue_record', shift='S1', op_id='record-1')
        appendix = signed['trial']
        self.assertEqual(appendix['shared'], shared)
        self.assertEqual(appendix['official'],
                         {'status': 'selected', 'seat': '乙', 'receipt': joints['乙']['receipt']})
        for seat in SEATS:
            self.assertEqual(appendix['seats'][seat]['terminal'], joints[seat]['terminal'])
            self.assertEqual(appendix['seats'][seat]['single']['receipt'],
                             singles[seat]['receipt'])
            self.assertEqual(appendix['seats'][seat]['joint']['receipt'], joints[seat]['receipt'])
        self.assertEqual([line['prompt_id'] for line in signed['lines']['甲']], ['U'])
        # 指定口径下点选被拒绝
        self.status('record', 'rejected', 'trial/decide', item_id=ITEM, op_id='judge', seat='甲',
                    receipt=joints['甲']['receipt'])
        self.restart('record')
        self.assertEqual(self.status('record', 'signed', 'lookup', resource='record',
                                     op_id='record-1'), signed)
        self.assertEqual(self.status('record', 'signed', 'issue_record', shift='S1',
                                     op_id='record-1'), signed)

    def test_return_without_joint(self):
        shared = self.shared_call()
        opened = self.open(official_seat='乙')
        self.install_all(opened)
        single = self.status('甲', 'called', 'trial/single', seat='甲', item_id=ITEM, op_id='X',
                             text='北门')
        terminals = {seat: self.status(seat, 'returned', 'trial/return', seat=seat, item_id=ITEM,
                                       op_id='end')['terminal']
                     for seat in SEATS}
        # 已交回后首次实叫拒绝
        self.status('甲', 'rejected', 'trial/joint', seat='甲', item_id=ITEM, op_id='J',
                    originals=[shared, single['receipt']])
        self.status('甲', 'rejected', 'trial/single', seat='甲', item_id=ITEM, op_id='X2',
                    text='又来一句')
        self.status('record', 'switched', 'switch_shift', shift='S1', op_id='cut')
        self.report_all(terminals)
        signed = self.status('record', 'signed', 'issue_record', shift='S1', op_id='record-1')
        appendix = signed['trial']
        self.assertEqual(appendix['official'], {'status': 'none'})
        self.assertEqual(appendix['seats']['甲']['single']['receipt'], single['receipt'])
        self.assertIsNone(appendix['seats']['甲']['joint'])
        self.assertIsNone(appendix['seats']['乙']['single'])
        self.assertIsNone(appendix['seats']['乙']['joint'])

    def test_open_validation(self):
        self.status('record', 'not_found', 'trial/open', shift='S1', item_id=ITEM, op_id='open',
                    shared_op_id='absent', official_seat='乙')
        self.status('record', 'called', 'call', seat='甲', op_id='U', text='开场')
        waiting = self.status('record', 'pending', 'trial/open', shift='S1', item_id=ITEM,
                              op_id='open', shared_op_id='U', official_seat='乙')
        self.assertEqual(waiting['reason'], 'shared_call_unverified')
        self.status('record', 'rejected', 'trial/open', shift='S1', item_id=ITEM, op_id='open',
                    shared_op_id='U', official_seat='甲')
        self.status('record', 'called', 'report', resource='call', op_id='U')
        opened = self.open(official_seat='乙')
        self.assertEqual(self.open(official_seat='乙'), opened)
        self.status('record', 'rejected', 'trial/open', shift='S1', item_id=ITEM, op_id='open',
                    shared_op_id='U', official_seat='甲')
        self.status('record', 'rejected', 'trial/open', shift='S1', item_id=ITEM, op_id='open-2',
                    shared_op_id='U', official_seat='乙')
        self.status('record', 'rejected', 'trial/open', shift='S1', item_id='other', op_id='open-3',
                    shared_op_id='U', official_seat='乙')
        result = self.req('record', 'trial/open', shift='S1', item_id='x', op_id='o',
                          shared_op_id='U')
        self.assertEqual(result['status'], 'rejected')
        self.assertEqual(result['reason'], 'official_seat_required')
        self.status('record', 'not_found', 'trial/status', item_id='absent')

    def test_seat_validation(self):
        shared = self.shared_call()
        opened = self.open(official_seat='乙')
        # 对席装单件与对席请求均拒绝
        self.status('甲', 'rejected', 'trial/install', seat='甲', op_id='install',
                    ticket=opened['tickets']['乙'])
        self.status('甲', 'rejected', 'trial/install', seat='乙', op_id='install',
                    ticket=opened['tickets']['乙'])
        self.status('甲', 'rejected', 'trial/install', seat='甲', op_id='install',
                    ticket='forged-ticket')
        self.install_all(opened)
        self.status('甲', 'not_found', 'trial/single', seat='甲', item_id='absent', op_id='X',
                    text='北门')
        single = self.status('甲', 'called', 'trial/single', seat='甲', item_id=ITEM, op_id='X',
                             text=' 北门 ')
        self.assertEqual(single['text'], ' 北门 ')
        self.assertEqual(self.status('甲', 'called', 'trial/single', seat='甲', item_id=ITEM,
                                     op_id='X', text=' 北门 '), single)
        self.status('甲', 'rejected', 'trial/single', seat='甲', item_id=ITEM, op_id='X',
                    text='改词')
        self.status('甲', 'rejected', 'trial/single', seat='甲', item_id=ITEM, op_id='X2',
                    text='再来一句')
        self.status('甲', 'not_found', 'trial/receipt', seat='甲', item_id=ITEM, op_id='absent')
        # 合读缺本席单句、共用原执不符均拒绝
        self.status('乙', 'rejected', 'trial/joint', seat='乙', item_id=ITEM, op_id='J',
                    originals=[shared, 'whatever'])
        forged_shared = dict(shared, text='伪造')
        self.status('甲', 'rejected', 'trial/joint', seat='甲', item_id=ITEM, op_id='J',
                    originals=[forged_shared, single['receipt']])
        result = self.req('甲', 'trial/joint', seat='甲', item_id=ITEM, op_id='J',
                          originals=[shared])
        self.assertEqual(result['status'], 'rejected')
        # 普通路径在席端不开放
        self.status('甲', 'not_found', 'call', seat='甲', op_id='ordinary', text='不办理')


class TeacherTrialTests(TrialCase):
    policy = 'teacher'

    def test_teacher_selects(self):
        shared = self.shared_call()
        opened = self.open()
        self.assertIsNone(opened['official_seat'])
        self.status('record', 'rejected', 'trial/open', shift='S1', item_id=ITEM, op_id='open',
                    shared_op_id='U', official_seat='乙')
        self.install_all(opened)
        singles = self.singles()
        joints = self.joints(shared, singles)
        for seat in SEATS:
            self.assertFalse(joints[seat]['official'])
        self.status('record', 'switched', 'switch_shift', shift='S1', op_id='cut')
        self.status('record', 'verified', 'trial/report', item_id=ITEM, seat='甲',
                    op_id='send-left', terminal=joints['甲']['terminal'])
        # 另一席欠报时也可选定已核收的合读
        decided = self.status('record', 'decided', 'trial/decide', item_id=ITEM, op_id='judge',
                              seat='甲', receipt=joints['甲']['receipt'])
        self.assertEqual(decided['official'],
                         {'status': 'selected', 'seat': '甲', 'receipt': joints['甲']['receipt']})
        waiting = self.status('record', 'pending', 'issue_record', shift='S1', op_id='record-1')
        self.assertIn({'code': 'trial_seat_unverified', 'seat': '乙'}, waiting['reasons'])
        # 重复认定拒绝，同号同参复领
        self.status('record', 'rejected', 'trial/decide', item_id=ITEM, op_id='second', seat='乙',
                    receipt=joints['乙']['receipt'])
        self.assertEqual(self.status('record', 'decided', 'trial/decide', item_id=ITEM,
                                     op_id='judge', seat='甲',
                                     receipt=joints['甲']['receipt'])['official'],
                         decided['official'])
        # 正式结论成立后另一席迟到仍按实核收
        self.status('record', 'verified', 'trial/report', item_id=ITEM, seat='乙',
                    op_id='send-right', terminal=joints['乙']['terminal'])
        signed = self.status('record', 'signed', 'issue_record', shift='S1', op_id='record-1')
        self.assertEqual(signed['trial']['official'], decided['official'])
        self.assertEqual(signed['trial']['seats']['乙']['joint']['receipt'],
                         joints['乙']['receipt'])

    def test_explicit_none_requires_both_seats(self):
        self.shared_call()
        opened = self.open()
        self.install_all(opened)
        single = self.status('甲', 'called', 'trial/single', seat='甲', item_id=ITEM, op_id='X',
                             text='北门')
        terminals = {seat: self.status(seat, 'returned', 'trial/return', seat=seat, item_id=ITEM,
                                       op_id='end')['terminal']
                     for seat in SEATS}
        self.status('record', 'switched', 'switch_shift', shift='S1', op_id='cut')
        self.status('record', 'verified', 'trial/report', item_id=ITEM, seat='甲',
                    op_id='send-left', terminal=terminals['甲'])
        # 未核收的席与未知原执不能点选
        waiting = self.status('record', 'pending', 'trial/decide', item_id=ITEM, op_id='judge',
                              seat=None, receipt=None)
        self.assertIn({'code': 'trial_seat_unverified', 'seat': '乙'}, waiting['reasons'])
        self.status('record', 'not_found', 'trial/decide', item_id=ITEM, op_id='judge-2',
                    seat='甲', receipt='absent')
        self.status('record', 'verified', 'trial/report', item_id=ITEM, seat='乙',
                    op_id='send-right', terminal=terminals['乙'])
        waiting = self.status('record', 'pending', 'issue_record', shift='S1', op_id='record-1')
        self.assertIn({'code': 'trial_official_unresolved'}, waiting['reasons'])
        decided = self.status('record', 'decided', 'trial/decide', item_id=ITEM, op_id='judge',
                              seat=None, receipt=None)
        self.assertEqual(decided['official'], {'status': 'none'})
        signed = self.status('record', 'signed', 'issue_record', shift='S1', op_id='record-1')
        self.assertEqual(signed['trial']['official'], {'status': 'none'})
        self.assertEqual(signed['trial']['seats']['甲']['single']['receipt'], single['receipt'])
        self.status('record', 'rejected', 'trial/decide', item_id=ITEM, op_id='judge-3', seat=None,
                    receipt=None)


if __name__ == '__main__':
    unittest.main()
