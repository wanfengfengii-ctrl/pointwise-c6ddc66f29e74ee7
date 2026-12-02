from desk.storage import BusinessError, nonempty
from script.sections import register_section


def initialize_rehearsal_sections(db, hall, sections):
    if db.execute('SELECT 1 FROM section_seed_runs WHERE hall = ?', (hall,)).fetchone():
        return
    if not isinstance(sections, list):
        raise BusinessError('invalid_seed_sections', 400)
    seen = set()
    for section in sections:
        if not isinstance(section, dict) or set(section) != {'section_id', 'text'}:
            raise BusinessError('invalid_seed_section', 400)
        section_id = nonempty(section['section_id'], 'section_id')
        text = nonempty(section['text'], 'text')
        if section_id in seen:
            raise BusinessError('duplicate_seed_section', 400)
        seen.add(section_id)
        if db.execute('SELECT 1 FROM sections WHERE hall = ? AND section_id = ?',
                      (hall, section_id)).fetchone() is None:
            register_section(db, hall, section_id, text)
    db.execute('INSERT INTO section_seed_runs(hall) VALUES (?)', (hall,))
