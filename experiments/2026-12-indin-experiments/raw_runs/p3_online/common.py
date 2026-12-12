"""Public planning inputs and the shared model-facing schema."""

from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
CASES = {
    'vise': {'project_id': '084e4a89-a29d-4bff-a3ab-1e34c640e3f7', 'part_count': 15, 'port': 17687,
             'step': 'data/raw/vise/虎钳装配体_complete.STEP'},
    'battery': {'project_id': '3f85f5b4-84d2-4670-b598-0e143402fcb2', 'part_count': 19, 'port': 7687,
                'step': 'data/raw/battery/zongzhuang.STEP'},
}
QUESTION = '''Generate a richly annotated assembly sequence for the supplied STEP assembly and source material. Each installed occurrence should be assigned to exactly one step as moving_part_ids (including the initial base placement). Distinguish parts already present in base_part_ids, actual product assembly from separate workstation handling, and hard assembly precedence from soft strategy. Fill prim, B_M, F, Theta, Gamma and cite traceable source references. Mark missing values as unknown, keep discordant source observations independently attributed, and do not invent settings or face identifiers. If preassembly could obstruct insertion, discuss the alternative and state whether it has actually been tested. Return precisely one JSON object in the supplied schema; do not copy any example or evidence into it as a result without support.'''


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def ref(path):
    return {'path': path.relative_to(REPO).as_posix(), 'sha256': sha(path.read_bytes()), 'bytes': path.stat().st_size}


def source(case, name):
    return next((REPO / 'results' / case).rglob(f'{name}_*'))


def make_input(case):
    cfg = CASES[case]
    if case == 'vise':
        cad = [source(case, alias) for alias in ('V10', 'V11')]
        parts, contact = read(cad[0])['parts'], read(cad[1])['contact_pairs']
        pdf = REPO / 'data/raw/vise/设计说明书正文.pdf'
        drawing = REPO / 'data/raw/vise/机用虎钳整套图纸/小零件图.png'
        assembly = drawing.with_name('机用虎钳装配图.png')
        text = subprocess.check_output(['pdftotext', '-enc', 'UTF-8', str(pdf), '-'], stderr=subprocess.DEVNULL).decode()
        pages = text.split('\f')
        documents = [{'id': f'Design:p{page}', 'text': ' '.join(pages[page - 1].split())} for page in (10, 27, 28)]
        documents.extend([
            {'id': 'AssemblyDrawing:BOM', 'text': '1 fixed seat; 2 jaw plates x2; 3 special screw; 4 moving jaw; 5 washer; 6 ring; 7 pin 4×20; 8 spindle; 9 nut block; 10 M8×18 screw x4; 11 washer. Sections show the spindle passing through seat and nut block, and the pin passing through ring/spindle.'},
            {'id': 'SmallParts:5,6,3', 'text': 'Item 5 washer outside Ø24, bore Ø13, thickness 4 mm. Item 6 ring has a paired Ø4 pin hole. Item 3 screw M10×1-5g6g.'},
            {'id': 'SmallParts:11', 'text': 'Item 11 washer outside Ø30, bore Ø19, thickness 4 mm.'},
        ])
        source_files = [pdf, drawing, assembly]
    else:
        from src.case_study.battery_kg_builder import parse_work_instruction_html

        cad = [source(case, 'B05')]
        observation = read(cad[0])
        parts, contact = observation['parts']['parts'], observation['contact_pairs']['contact_pairs']
        work = next((REPO / 'data/raw/battery').rglob('*.html'))
        documents = [{'id': f'WorkInstruction:P{row.number}', **asdict(row)} for row in parse_work_instruction_html(work)]
        source_files = [work]
    ids = {row['id'] for row in parts}
    assert len(ids) == cfg['part_count']
    tracks = [{key: row[key] for key in ('id', 'name', 'bbox', 'face_count')} for row in parts]
    pairs = [{'pair_id': row['pair_id'], 'part_ids': [row['part_a']['id'], row['part_b']['id']],
              'relation_type': row['relation_type'], 'top_face_pairs': [
                  [x['face_id'], x['other_face_id'], x['distance']] for x in row['top_face_pairs']]} for row in contact]
    return {'schema': 'indin/online-observations/v1', 'case': case, 'project_id': cfg['project_id'], 'question': QUESTION,
            'occurrences': tracks, 'nominal_contact_candidates': pairs, 'source_text': documents,
            'input_files': [ref(path) for path in [REPO / cfg['step'], *cad, *source_files]]}
