from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from desk.http_service import DEFAULT_SEED, request_json, running_server


class RehearsalCase(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.db = self.directory / 'test.sqlite'
        self._service = None
        self.addCleanup(self.stop)
        self.start()

    def start(self, seed=DEFAULT_SEED):
        service = running_server(self.db, seed)
        self.port = service.__enter__()
        self._service = service

    def stop(self):
        if self._service is not None:
            self._service.__exit__(None, None, None)
            self._service = None

    def reopen(self, seed=DEFAULT_SEED):
        self.stop()
        self.start(seed)

    def req(self, path, **values):
        return request_json(self.port, '/' + path, **values)

    def status(self, expected, path, **values):
        result = self.req(path, **values)
        self.assertEqual(result['status'], expected, result)
        return result

    def call(self, op_id, seat, *, report=True, **argument):
        receipt = self.status('called', 'call', op_id=op_id, seat=seat, **argument)
        if report:
            self.assertEqual(self.status('called', 'report', resource='call', op_id=op_id), receipt)
        return receipt

    def parents(self, *, report_b=True):
        a = self.call('A', '甲', text='灯亮了')
        b = self.call('B', '乙', report=report_b, text='请入场')
        return a, b

    def open_joint(self, op_id='J', originals=None):
        if originals is None:
            originals = ['A', 'B']
        return self.status('opened', 'open_joint', seat='乙', op_id=op_id, originals=originals)

    def cut(self, shift='S1', op_id='cut-1'):
        return self.status('switched', 'switch_shift', hall='石桥', shift=shift, op_id=op_id)

    def issue(self, status='signed', shift='S1', op_id='R1'):
        return self.status(status, 'issue_record', hall='石桥', shift=shift, op_id=op_id)

    def lookup(self, status, resource, op_id):
        return self.status(status, 'lookup', resource=resource, op_id=op_id)
