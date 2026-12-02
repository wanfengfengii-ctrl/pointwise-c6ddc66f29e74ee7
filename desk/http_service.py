import argparse
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from inspect import signature
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from desk.accept import call
from desk.storage import BusinessError, SEATS, install_schema, nonempty, transaction, valid_seat
from handover.cut import switch_shift
from handover.roster import initialize_roster, read_current_shift
from joint.opening import open_joint
from joint.settle import settle_joint
from record.issue import issue_record
from record.retrieve import lookup
from script.card_issue import issue_card
from script.card_read import list_seat_cards, read_card
from script.rehearsal_setup import initialize_rehearsal_sections
from script.sections import read_section, register_section
from trial.meta import configure_policy
from trial.opening import open_trial, trial_policy
from trial.seats import install_ticket, joint_call, return_part, seat_receipt, single_call
from trial.verify import decide_trial, report_trial, trial_status


DEFAULT_SEED = Path(__file__).resolve().parent.parent / 'samples' / 'rehearsal.json'
MAX_BODY = 262144


def _report(db, hall, resource, op_id):
    if resource not in ('call', 'joint'):
        raise BusinessError('invalid_report_resource', 400)
    return lookup(db, hall, resource, op_id)


def _current_shift(db, hall):
    return {'status': 'current', **read_current_shift(db, hall)}


ROUTES = {
    '/register_section': register_section, '/read_section': read_section,
    '/issue_card': issue_card, '/read_card': read_card, '/list_seat_cards': list_seat_cards,
    '/current_shift': _current_shift, '/call': call, '/open_joint': open_joint,
    '/settle_joint': settle_joint, '/report': _report, '/switch_shift': switch_shift,
    '/issue_record': issue_record, '/lookup': lookup,
}
RECORD_ROUTES = {
    **ROUTES,
    '/trial/policy': trial_policy, '/trial/open': open_trial, '/trial/report': report_trial,
    '/trial/decide': decide_trial, '/trial/status': trial_status,
}
SEAT_ROUTES = {
    '/trial/install': install_ticket, '/trial/single': single_call, '/trial/joint': joint_call,
    '/trial/return': return_part, '/trial/receipt': seat_receipt,
}
RESULT_CODES = {'pending': 202, 'not_found': 404}


def make_handler(db_path, hall, routes, role='record'):
    signatures = {path: signature(operation) for path, operation in routes.items()}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def _read_object(self):
            if self.headers.get_content_type() != 'application/json':
                raise BusinessError('json_content_type_required', 400)
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= MAX_BODY:
                    raise ValueError('body size')
                payload = json.loads(self.rfile.read(length).decode('utf-8'))
            except (ValueError, RecursionError) as error:
                raise BusinessError('invalid_json_body', 400) from error
            if not isinstance(payload, dict):
                raise BusinessError('json_object_required', 400)
            if payload.pop('hall', hall) != hall:
                raise BusinessError('unknown_rehearsal', 404)
            return payload

        def _send_json(self, code, result):
            body = json.dumps(result, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            try:
                operation = routes.get(self.path)
                if operation is None:
                    raise BusinessError('unknown_endpoint', 404)
                payload = self._read_object()
                try:
                    signatures[self.path].bind(None, hall, **payload)
                except TypeError as error:
                    raise BusinessError('invalid_request_fields', 400) from error
                if role in SEATS:
                    valid_seat(payload['seat'])
                    if payload['seat'] != role:
                        raise BusinessError('wrong_seat')
                with transaction(db_path) as db:
                    result = operation(db, hall, **payload)
                code = RESULT_CODES.get(result['status'], 200)
            except BusinessError as error:
                code = error.status
                category = 'not_found' if code == 404 else 'rejected'
                result = {'status': category, 'reason': error.reason}
            except sqlite3.OperationalError as error:
                error_code = getattr(error, 'sqlite_errorcode', 0) & 255
                if error_code not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise
                code = 503
                result = {'status': 'pending', 'reason': 'storage_busy'}
            self._send_json(code, result)

    return Handler


def create_server(db_path, seed_path, port, role='record', policy=None):
    seed = json.loads(Path(seed_path).read_text(encoding='utf-8'))
    if not isinstance(seed, dict):
        raise BusinessError('invalid_seed', 400)
    hall = nonempty(seed.get('hall'), 'hall')
    install_schema(db_path)
    with transaction(db_path) as db:
        initialize_rehearsal_sections(db, hall, seed.get('sections'))
        initialize_roster(db, hall)
        if role not in SEATS:
            configure_policy(db, hall, policy)
    routes = SEAT_ROUTES if role in SEATS else RECORD_ROUTES
    return ThreadingHTTPServer(('127.0.0.1', port), make_handler(db_path, hall, routes, role))


def serve(db_path, seed_path=DEFAULT_SEED, port=8765):
    with create_server(db_path, seed_path, port) as server:
        print(f'Listening on 127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


@contextmanager
def running_server(db_path, seed_path=DEFAULT_SEED, role='record', policy=None):
    with create_server(db_path, seed_path, 0, role=role, policy=policy) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def request_json(port, path, **payload):
    request = Request(f'http://127.0.0.1:{port}{path}',
                      data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                      headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urlopen(request, timeout=5) as response:
            return json.load(response)
    except HTTPError as response:
        with response:
            return json.load(response)


def _expect(result, status):
    if result['status'] != status:
        raise RuntimeError(f'expected {status}, received {result}')
    return result


def demo():
    cards = json.loads(DEFAULT_SEED.read_text(encoding='utf-8'))['cards']
    with TemporaryDirectory() as directory, running_server(Path(directory) / 'rehearsal.sqlite') as port:
        def send(path, **values):
            return request_json(port, path, **values)

        def report(op_id):
            return _expect(send('/report', resource='call', op_id=op_id), 'called')

        for card in cards:
            _expect(send('/issue_card', **card), 'issued')
        for op_id, card in zip(('A', 'B'), cards):
            claimed = _expect(send('/read_card', seat=card['seat'], prompt_id=card['prompt_id']), 'issued')
            _expect(send('/call', seat=claimed['seat'], op_id=op_id, text=claimed['text']), 'called')
        report('A')
        _expect(send('/open_joint', seat='乙', op_id='J', originals=['A', 'B']), 'opened')
        _expect(send('/switch_shift', hall='石桥', shift='S1', op_id='cut-1'), 'switched')
        _expect(send('/lookup', resource='call', op_id='B'), 'called')
        waiting = _expect(send('/issue_record', shift='S1', op_id='C1'), 'pending')
        _expect(send('/call', seat='乙', op_id='N', text='灯亮了'), 'called')
        new_call = report('N')
        _expect(send('/call', seat='乙', op_id='deliver-J', joint_id='J'), 'called')
        joint = report('deliver-J')
        old_record = _expect(send('/issue_record', shift='S1', op_id='C1'), 'signed')
        _expect(send('/switch_shift', shift='S2', op_id='cut-2'), 'switched')
        new_record = _expect(send('/issue_record', shift='S2', op_id='C2'), 'signed')

    expected = {'before_joint': 'pending', 'new_shift': 'S2', 'joint_shift': 'S1',
                'joint_sequence': 3, 'text': '灯亮了\n请入场', 'originals': ['A', 'B']}
    actual = {'before_joint': waiting['status'], 'new_shift': new_call['shift'],
              'joint_shift': joint['shift'], 'joint_sequence': joint['sequence'],
              'text': joint['text'], 'originals': joint['originals']}
    downstream_expected = {'old': {'甲': ['A'], '乙': ['B', 'J']}, 'new': {'甲': [], '乙': ['N']}}
    downstream_actual = {name: {seat: [line['prompt_id'] for line in lines]
                                for seat, lines in record['lines'].items()}
                         for name, record in (('old', old_record), ('new', new_record))}
    if (actual, downstream_actual) != (expected, downstream_expected):
        raise RuntimeError(f'Unexpected rehearsal results: {actual}, {downstream_actual}')
    evidence = {'case_id': 'T5', 'input': {'cards': cards, 'joint_originals': ['A', 'B'],
                                          'delivery_order': ['A', 'B', 'cut-1', 'N', 'J']},
                'expected': expected, 'actual': actual,
                'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
                'code_paths': ['joint/parents.py', 'joint/perform.py', 'handover/pending.py', 'record/lines.py'],
                'oracle': '手算乙席先 B 再 N 后 J。班次由 A、B 的实际 S1 确定，签存按实际班次取号。'}
    print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False))
    print(json.dumps({'old_record': old_record, 'new_record': new_record}, ensure_ascii=False))


def demo_trial():
    with TemporaryDirectory() as directory, ExitStack() as servers:
        base = Path(directory)
        ports = {role: servers.enter_context(running_server(base / f'{role}.sqlite', role=role))
                 for role in ('record', *SEATS)}

        def send(role, path, **payload):
            return request_json(ports[role], path, **payload)

        policy = send('record', '/trial/policy')['policy']
        shared = _expect(send('record', '/call', seat='甲', op_id='U', text='开场'), 'called')
        _expect(send('record', '/report', resource='call', op_id='U'), 'called')
        opening = {'shift': 'S1', 'item_id': 'entrance', 'op_id': 'open', 'shared_op_id': 'U'}
        if policy == 'designated':
            opening['official_seat'] = '乙'
        opened = _expect(send('record', '/trial/open', **opening), 'opened')
        for seat in SEATS:
            _expect(send(seat, '/trial/install', seat=seat, op_id='install',
                         ticket=opened['tickets'][seat]), 'installed')
        singles = {}
        for seat, text in (('甲', '北门'), ('乙', '南门')):
            singles[seat] = _expect(send(seat, '/trial/single', seat=seat, item_id='entrance',
                                         op_id='X', text=text), 'called')
        joints = {}
        for seat in SEATS:
            joints[seat] = _expect(send(seat, '/trial/joint', seat=seat, item_id='entrance',
                                        op_id='J', originals=[opened['shared'],
                                                              singles[seat]['receipt']]), 'called')
        _expect(send('record', '/switch_shift', shift='S1', op_id='cut'), 'switched')
        for seat in SEATS:
            _expect(send('record', '/trial/report', item_id='entrance', seat=seat,
                         op_id=f'send-{seat}', terminal=joints[seat]['terminal']), 'verified')
        if policy == 'teacher':
            _expect(send('record', '/trial/decide', item_id='entrance', op_id='judge', seat='甲',
                         receipt=joints['甲']['receipt']), 'decided')
        signed = _expect(send('record', '/issue_record', shift='S1', op_id='record-1'), 'signed')
    print('POINTWISE_TRIAL ' + json.dumps({'policy': policy, 'official': signed['trial']['official'],
                                           'joints': {seat: joints[seat]['text'] for seat in SEATS}},
                                          ensure_ascii=False))
    print(json.dumps(signed, ensure_ascii=False))


def main(argv=None):
    parser = argparse.ArgumentParser(description='石桥读剧馆交班服务')
    commands = parser.add_subparsers(dest='command', required=True)
    live = commands.add_parser('serve')
    live.add_argument('--db', type=Path, required=True)
    live.add_argument('--seed', type=Path, default=DEFAULT_SEED)
    live.add_argument('--port', type=int, default=8765)
    commands.add_parser('demo')
    options = parser.parse_args(argv)
    if options.command == 'serve':
        serve(options.db, options.seed, options.port)
    else:
        demo()
        demo_trial()


if __name__ == '__main__':
    main()
