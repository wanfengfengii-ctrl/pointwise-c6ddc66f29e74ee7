import os

from desk.storage import BusinessError

POLICIES = ('designated', 'teacher')
DEFAULT_POLICY = 'designated'


def configure_policy(db, hall, policy=None):
    policy = policy or os.environ.get('REHEARSAL_TRIAL_POLICY') or DEFAULT_POLICY
    if policy not in POLICIES:
        raise BusinessError('invalid_trial_policy', 400)
    db.execute('INSERT INTO hall_meta(hall, policy) VALUES (?, ?) ON CONFLICT(hall) DO NOTHING',
               (hall, policy))


def read_policy(db, hall):
    row = db.execute('SELECT policy FROM hall_meta WHERE hall = ?', (hall,)).fetchone()
    if row is None:
        configure_policy(db, hall)
        row = db.execute('SELECT policy FROM hall_meta WHERE hall = ?', (hall,)).fetchone()
    return row['policy']
