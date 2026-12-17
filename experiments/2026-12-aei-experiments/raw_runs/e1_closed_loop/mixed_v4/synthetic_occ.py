"""Repeat the unchanged Boolean fixture in this independent cohort."""
from pathlib import Path

here=Path(__file__).resolve().parent
source=here.parent/'segmented_v2/synthetic_occ.py'
exec(compile(source.read_text(encoding='utf-8'),str(source),'exec'),{'__file__':__file__,'__name__':'__main__'})
