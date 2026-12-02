from dataclasses import dataclass

from desk.original_receipt import read_prompt_receipt
from desk.storage import BusinessError
from desk.voice_log import VoiceLine


@dataclass(frozen=True)
class ParentPair:
    first: VoiceLine
    second: VoiceLine

    @property
    def shift(self):
        return self.first.shift

    @property
    def originals(self):
        return (self.first.prompt_id, self.second.prompt_id)


def resolve_parents(db, hall, originals):
    first, second = (read_prompt_receipt(db, hall, prompt_id) for prompt_id in originals)
    if first is None or second is None:
        return None
    if first.line.shift != second.line.shift:
        raise BusinessError('sources_from_different_shifts')
    return ParentPair(first.line, second.line)


def compose_joint_text(parents):
    return '\n'.join((parents.first.text, parents.second.text))
