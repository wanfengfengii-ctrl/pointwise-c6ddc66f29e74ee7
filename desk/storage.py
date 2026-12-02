import sqlite3
from contextlib import closing, contextmanager


SEATS = ('甲', '乙')


class BusinessError(Exception):
    def __init__(self, reason, status=409):
        super().__init__(reason)
        self.reason = reason
        self.status = status


def nonempty(value, field):
    if not isinstance(value, str) or not value.strip():
        raise BusinessError(f'invalid_{field}', 400)
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as error:
        raise BusinessError(f'invalid_{field}', 400) from error
    return value


def valid_seat(seat):
    if seat not in SEATS:
        raise BusinessError('invalid_seat', 400)
    return seat


SCHEMA = '''
CREATE TABLE IF NOT EXISTS sections (
    hall TEXT NOT NULL, section_id TEXT NOT NULL, text TEXT NOT NULL,
    PRIMARY KEY (hall, section_id)
);
CREATE TABLE IF NOT EXISTS section_seed_runs (hall TEXT PRIMARY KEY NOT NULL);
CREATE TABLE IF NOT EXISTS cards (
    hall TEXT NOT NULL, prompt_id TEXT NOT NULL, section_id TEXT NOT NULL,
    seat TEXT NOT NULL, text TEXT NOT NULL,
    PRIMARY KEY (hall, prompt_id),
    FOREIGN KEY (hall, section_id) REFERENCES sections(hall, section_id)
);
CREATE TABLE IF NOT EXISTS shifts (
    hall TEXT NOT NULL, shift TEXT NOT NULL, position INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('current', 'closed', 'reconciled')),
    PRIMARY KEY (hall, shift), UNIQUE (hall, position)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_current_shift ON shifts(hall) WHERE state = 'current';
CREATE TABLE IF NOT EXISTS shift_changes (
    hall TEXT NOT NULL, op_id TEXT NOT NULL, old_shift TEXT NOT NULL, new_shift TEXT NOT NULL,
    PRIMARY KEY (hall, op_id), UNIQUE (hall, old_shift),
    FOREIGN KEY (hall, old_shift) REFERENCES shifts(hall, shift),
    FOREIGN KEY (hall, new_shift) REFERENCES shifts(hall, shift)
);
CREATE TABLE IF NOT EXISTS seat_sequences (
    hall TEXT NOT NULL, seat TEXT NOT NULL, value INTEGER NOT NULL CHECK (value >= 0),
    PRIMARY KEY (hall, seat)
);
CREATE TABLE IF NOT EXISTS call_requests (
    hall TEXT NOT NULL, op_id TEXT NOT NULL, seat TEXT NOT NULL, text TEXT, joint_id TEXT,
    PRIMARY KEY (hall, op_id), CHECK ((text IS NULL) <> (joint_id IS NULL))
);
CREATE TABLE IF NOT EXISTS voice_lines (
    hall TEXT NOT NULL, prompt_id TEXT NOT NULL, shift TEXT NOT NULL,
    seat TEXT NOT NULL, sequence INTEGER NOT NULL CHECK (sequence > 0), text TEXT NOT NULL,
    first_source TEXT, second_source TEXT,
    PRIMARY KEY (hall, prompt_id), UNIQUE (hall, seat, sequence),
    CHECK ((first_source IS NULL) = (second_source IS NULL)),
    FOREIGN KEY (hall, shift) REFERENCES shifts(hall, shift),
    FOREIGN KEY (hall, first_source) REFERENCES voice_lines(hall, prompt_id),
    FOREIGN KEY (hall, second_source) REFERENCES voice_lines(hall, prompt_id)
);
CREATE INDEX IF NOT EXISTS voice_by_shift ON voice_lines(hall, shift, seat, sequence);
CREATE TABLE IF NOT EXISTS call_receipts (
    hall TEXT NOT NULL, op_id TEXT NOT NULL, prompt_id TEXT NOT NULL,
    PRIMARY KEY (hall, op_id), UNIQUE (hall, prompt_id),
    FOREIGN KEY (hall, op_id) REFERENCES call_requests(hall, op_id),
    FOREIGN KEY (hall, prompt_id) REFERENCES voice_lines(hall, prompt_id)
);
CREATE TABLE IF NOT EXISTS joint_orders (
    hall TEXT NOT NULL, joint_id TEXT NOT NULL, seat TEXT NOT NULL,
    first_source TEXT NOT NULL, second_source TEXT NOT NULL,
    shift TEXT, state TEXT NOT NULL CHECK (state IN ('waiting', 'open', 'called', 'uncalled')),
    terminal_op TEXT,
    CHECK ((state = 'waiting') = (shift IS NULL)),
    CHECK ((state = 'called') = (terminal_op IS NOT NULL)),
    PRIMARY KEY (hall, joint_id),
    FOREIGN KEY (hall, shift) REFERENCES shifts(hall, shift),
    FOREIGN KEY (hall, terminal_op) REFERENCES call_receipts(hall, op_id)
);
CREATE INDEX IF NOT EXISTS joint_by_shift ON joint_orders(hall, shift, joint_id);
CREATE TABLE IF NOT EXISTS verified_results (
    hall TEXT NOT NULL, prompt_id TEXT NOT NULL, shift TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('called', 'uncalled')), receipt_op TEXT,
    CHECK ((outcome = 'called') = (receipt_op IS NOT NULL)),
    PRIMARY KEY (hall, prompt_id),
    FOREIGN KEY (hall, shift) REFERENCES shifts(hall, shift),
    FOREIGN KEY (hall, receipt_op) REFERENCES call_receipts(hall, op_id)
);
CREATE TABLE IF NOT EXISTS record_requests (
    hall TEXT NOT NULL, op_id TEXT NOT NULL, shift TEXT NOT NULL,
    PRIMARY KEY (hall, op_id),
    FOREIGN KEY (hall, shift) REFERENCES shifts(hall, shift)
);
CREATE TABLE IF NOT EXISTS hall_meta (
    hall TEXT PRIMARY KEY NOT NULL, policy TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trial_open_requests (
    hall TEXT NOT NULL, op_id TEXT NOT NULL, item_id TEXT NOT NULL, shift TEXT NOT NULL,
    shared_op_id TEXT NOT NULL, official_seat TEXT,
    PRIMARY KEY (hall, op_id)
);
CREATE TABLE IF NOT EXISTS trial_items (
    hall TEXT NOT NULL, item_id TEXT NOT NULL, shift TEXT NOT NULL, open_op_id TEXT NOT NULL,
    shared_op_id TEXT NOT NULL, shared_snapshot TEXT NOT NULL,
    policy TEXT NOT NULL, official_seat TEXT, nonce TEXT NOT NULL,
    tickets_json TEXT NOT NULL, open_result TEXT NOT NULL,
    official_status TEXT NOT NULL CHECK (official_status IN ('pending', 'none', 'selected')),
    official_choice_seat TEXT, official_receipt TEXT,
    PRIMARY KEY (hall, item_id), UNIQUE (hall, shift), UNIQUE (hall, open_op_id)
);
CREATE TABLE IF NOT EXISTS trial_reports (
    hall TEXT NOT NULL, item_id TEXT NOT NULL, op_id TEXT NOT NULL,
    seat TEXT NOT NULL, terminal TEXT NOT NULL, result TEXT NOT NULL,
    PRIMARY KEY (hall, item_id, op_id)
);
CREATE TABLE IF NOT EXISTS trial_seats (
    hall TEXT NOT NULL, item_id TEXT NOT NULL, seat TEXT NOT NULL,
    terminal TEXT NOT NULL, single_json TEXT, joint_json TEXT,
    PRIMARY KEY (hall, item_id, seat)
);
CREATE TABLE IF NOT EXISTS trial_decisions (
    hall TEXT NOT NULL, item_id TEXT NOT NULL, op_id TEXT NOT NULL,
    seat TEXT, receipt TEXT, official_json TEXT,
    PRIMARY KEY (hall, item_id, op_id)
);
CREATE TABLE IF NOT EXISTS seat_items (
    hall TEXT NOT NULL, item_id TEXT NOT NULL, seat TEXT NOT NULL,
    ticket TEXT NOT NULL, payload TEXT NOT NULL,
    single_json TEXT, joint_json TEXT, terminal TEXT,
    PRIMARY KEY (hall, item_id)
);
CREATE TABLE IF NOT EXISTS seat_operations (
    hall TEXT NOT NULL, item_id TEXT NOT NULL, op_id TEXT NOT NULL,
    kind TEXT NOT NULL, request_json TEXT NOT NULL, result_json TEXT NOT NULL,
    PRIMARY KEY (hall, item_id, op_id)
);
CREATE TABLE IF NOT EXISTS signed_records (
    hall TEXT NOT NULL, op_id TEXT NOT NULL, shift TEXT NOT NULL, snapshot TEXT NOT NULL,
    PRIMARY KEY (hall, op_id), UNIQUE (hall, shift),
    FOREIGN KEY (hall, op_id) REFERENCES record_requests(hall, op_id),
    FOREIGN KEY (hall, shift) REFERENCES shifts(hall, shift)
);
'''


def connect(path):
    db = sqlite3.connect(path, timeout=3, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


def install_schema(path):
    with closing(connect(path)) as db:
        db.executescript('BEGIN IMMEDIATE;\n' + SCHEMA + '\nCOMMIT;')


@contextmanager
def transaction(path):
    with closing(connect(path)) as db:
        db.execute('BEGIN IMMEDIATE')
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
