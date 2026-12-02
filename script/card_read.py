from desk.storage import BusinessError, nonempty, valid_seat
from script.card_issue import IssuedCard
from script.card_rules import card_applies_to_seat


def read_card(db, hall, seat, prompt_id):
    valid_seat(seat)
    nonempty(prompt_id, 'prompt_id')
    row = db.execute('''SELECT prompt_id, section_id, seat, text FROM cards
                        WHERE hall = ? AND prompt_id = ?''', (hall, prompt_id)).fetchone()
    if row is None or not card_applies_to_seat(row['seat'], seat):
        raise BusinessError('card_unavailable', 404)
    return IssuedCard(**dict(row)).result()


def list_seat_cards(db, hall, seat):
    valid_seat(seat)
    rows = db.execute('''SELECT prompt_id, section_id, seat, text FROM cards
                         WHERE hall = ? ORDER BY prompt_id''', (hall,))
    return {'status': 'listed', 'cards': [IssuedCard(**dict(row)).result() for row in rows
                                          if card_applies_to_seat(row['seat'], seat)]}
