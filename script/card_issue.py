from dataclasses import asdict, dataclass

from desk.storage import BusinessError
from script.card_rules import validate_card_request


@dataclass(frozen=True)
class IssuedCard:
    prompt_id: str
    section_id: str
    seat: str
    text: str

    def result(self):
        return {'status': 'issued', **asdict(self)}


def issue_card(db, hall, section_id, seat, prompt_id, text):
    validate_card_request(db, hall, section_id, seat, prompt_id, text)
    inserted = db.execute('''INSERT INTO cards(hall, prompt_id, section_id, seat, text)
                             VALUES (?, ?, ?, ?, ?) ON CONFLICT(hall, prompt_id) DO NOTHING''',
                          (hall, prompt_id, section_id, seat, text))
    if inserted.rowcount != 1:
        raise BusinessError('card_already_issued')
    return IssuedCard(prompt_id, section_id, seat, text).result()
