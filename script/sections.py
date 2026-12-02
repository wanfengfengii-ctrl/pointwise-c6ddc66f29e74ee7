from dataclasses import asdict, dataclass

from desk.storage import BusinessError, nonempty


@dataclass(frozen=True)
class Section:
    section_id: str
    text: str

    def result(self):
        return {'status': 'registered', **asdict(self)}


def register_section(db, hall, section_id, text):
    section = Section(nonempty(section_id, 'section_id'), nonempty(text, 'text'))
    db.execute('''INSERT INTO sections(hall, section_id, text) VALUES (?, ?, ?)
                  ON CONFLICT(hall, section_id) DO UPDATE SET text = excluded.text''',
               (hall, section.section_id, section.text))
    return section.result()


def read_section(db, hall, section_id):
    nonempty(section_id, 'section_id')
    row = db.execute('SELECT text FROM sections WHERE hall = ? AND section_id = ?',
                     (hall, section_id)).fetchone()
    if row is None:
        raise BusinessError('unknown_section', 404)
    return Section(section_id, row['text']).result()
