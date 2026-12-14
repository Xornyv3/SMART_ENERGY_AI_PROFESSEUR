"""Catalogue local : provenance reconnue par empreinte, jamais par un libellé du CSV."""
import hashlib
import json
from src.data import ROOT


def collections():
    return [(ROOT / 'data/examples/horaires/reels', 'batiments_reels_horaires.zip'),
            (ROOT / 'data/examples/horaires/simulations', 'batiments_simules_horaires.zip')]


def catalog():
    records = []
    for folder, _ in collections():
        path = folder / 'manifest.json'
        if path.exists():
            records.extend(json.loads(path.read_text(encoding='utf-8'))['files'])
    return records


def example_path(filename):
    for folder, archive in collections():
        manifest = folder / 'manifest.json'
        if not manifest.exists():
            continue
        names = {item['filename'] for item in json.loads(manifest.read_text(encoding='utf-8'))['files']} | {archive}
        if filename in names and filename == (folder / filename).name and (folder / filename).is_file():
            return folder / filename
    return None


def identify(raw):
    fingerprint = hashlib.sha256(raw).hexdigest()
    return next((item for item in catalog() if item['sha256'] == fingerprint), None)
