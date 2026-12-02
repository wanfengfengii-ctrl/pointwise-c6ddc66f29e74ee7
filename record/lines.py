from dataclasses import dataclass

from desk.storage import SEATS
from desk.voice_log import read_shift_voice_lines


@dataclass(frozen=True)
class RecordLine:
    prompt_id: str
    sequence: int
    text: str
    originals: tuple[str, ...]

    def result(self):
        return {'prompt_id': self.prompt_id, 'sequence': self.sequence,
                'text': self.text, 'originals': list(self.originals)}


def build_record_lines(db, hall, shift):
    by_seat = {seat: [] for seat in SEATS}
    for voice in read_shift_voice_lines(db, hall, shift, confirmed_only=True):
        by_seat[voice.seat].append(RecordLine(voice.prompt_id, voice.sequence, voice.text, voice.originals))
    return {seat: [line.result() for line in sorted(lines, key=lambda line: line.sequence)]
            for seat, lines in by_seat.items()}
