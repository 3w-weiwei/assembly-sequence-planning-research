"""Check an explicit translation role from an unadmitted model candidate."""

import argparse
from copy import deepcopy
from pathlib import Path

from common import CASES, dump, read, ref
from run import geometry_check


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=CASES)
    parser.add_argument('run', type=Path)
    args = parser.parse_args()
    source = args.run / 'candidate.json'
    candidate = read(source)
    diagnostic = deepcopy(candidate)
    adapter = []
    for index, step in enumerate(diagnostic.get('sequence_steps', [])):
        interface = step.setdefault('interface_spec', {})
        for role in ('base_part_ids', 'moving_part_ids'):
            if role not in interface and isinstance(step.get(role), list):
                interface[role] = step[role]
                adapter.append({'source': ['sequence_steps', index, role],
                                'geometry_reader': ['sequence_steps', index, 'interface_spec', role],
                                'value': step[role]})
    output = args.run / 'non_admitted_geometry'
    output.mkdir(exist_ok=False)
    dump(output / 'role_mapping.json', {'source': ref(source.resolve()), 'mapping': adapter,
        'note': 'Moves only existing, explicit instance-role arrays to the geometry reader. No model or scoring field is changed.'})
    result = geometry_check(args.case, diagnostic, read(args.run / 'input.json'), output.resolve())
    dump(output / 'status.json', result)
    print(args.case, result['status'])


if __name__ == '__main__':
    main()
