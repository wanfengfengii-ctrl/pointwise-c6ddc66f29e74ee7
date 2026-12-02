from desk.storage import BusinessError, nonempty, valid_seat
from script.sections import read_section


def validate_card_request(db, hall, section_id, seat, prompt_id, text):
    valid_seat(seat)
    nonempty(prompt_id, 'prompt_id')
    nonempty(text, 'text')
    try:
        read_section(db, hall, section_id)
    except BusinessError as error:
        if error.reason == 'unknown_section':
            raise BusinessError('unknown_card_section') from error
        raise


def card_applies_to_seat(card_seat, requested_seat):
    return card_seat == requested_seat
