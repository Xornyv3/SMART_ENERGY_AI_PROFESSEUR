"""API locale : une analyse par import, paramètres conservés en mémoire seulement."""
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from uuid import uuid4
from typing import Literal
import pandas as pd
from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, FileResponse
from pydantic import BaseModel, Field, ConfigDict
from scipy.spatial.distance import pdist, squareform
from backend.analysis import analyze, inspect, MAX_BYTES
from backend.forecasting import evaluate_horizons, forecast_session
from backend.clustering import run_clustering
from backend.examples import catalog, example_path
from src.data import ROOT, sha256

app = FastAPI(title='Smart Energy AI', version='2.0')
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'],
                   allow_methods=['GET', 'POST'], allow_headers=['Content-Type'])
executor = ThreadPoolExecutor(max_workers=2)
jobs, analyses = {}, {}
lock = Lock()


async def read_upload(file):
    if not file.filename or not file.filename.lower().endswith('.csv'):
        raise HTTPException(400, 'Choisissez un fichier .csv.')
    data = await file.read(MAX_BYTES+1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, 'Le fichier dépasse 20 Mo.')
    return data


def launch(raw, mapping, example=False, building='Bâtiment importé', dataset='historique.csv'):
    with lock:
        if sum(j['status'] in ('queued', 'running') for j in jobs.values()) >= 4:
            raise HTTPException(429, 'Plusieurs analyses sont en cours. Réessayez dans quelques instants.')
        while len(jobs) >= 20:
            oldest = next((key for key, job in jobs.items() if job['status'] in ('completed', 'failed')), None)
            if oldest is None:
                raise HTTPException(429, 'Plusieurs analyses sont déjà en cours.')
            del jobs[oldest]
            analyses.pop(oldest, None)
        ident = uuid4().hex
        jobs[ident] = {'id': ident, 'status': 'queued', 'progress': 0, 'message': 'En attente', 'result': None, 'error': None}
    def work():
        def update(progress, message):
            with lock:
                jobs[ident].update(status='running', progress=progress, message=message)
        try:
            artifacts = {}
            result = analyze(raw, mapping, update, example, artifacts)
            capabilities, bundles = evaluate_horizons(artifacts['data'], update)
            result.update(capabilities=capabilities, analysis_id=ident, building=building, dataset=dataset, session_only=True)
            artifacts.update(future_models=bundles, capabilities=capabilities)
            with lock:
                analyses[ident] = artifacts
                jobs[ident].update(status='completed', progress=100, message='Analyse terminée', result=result)
        except ValueError as exc:
            with lock:
                jobs[ident].update(status='failed', error=str(exc), message='Vérifiez le fichier')
        except Exception:
            logging.exception('Analyse impossible')
            with lock:
                jobs[ident].update(status='failed', error='Le calcul a échoué. Vérifiez le fichier et réessayez.', message='Analyse interrompue')
    executor.submit(work)
    return {'id': ident, 'status': 'queued'}


@app.get('/api/health')
def health():
    return {'status': 'ok', 'session_only': True, 'regression': 'sklearn'}


@app.post('/api/inspect')
async def inspect_file(file: UploadFile = File(...)):
    try:
        return inspect(await read_upload(file))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post('/api/jobs')
async def create_job(file: UploadFile = File(...), mapping: str = Form('{}'), building: str = Form('Bâtiment importé')):
    raw = await read_upload(file)
    try:
        choices = json.loads(mapping)
        if not isinstance(choices, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in choices.items()):
            raise ValueError('Association des colonnes incorrecte.')
        if not building.strip() or len(building) > 100:
            raise ValueError('Indiquez un nom de bâtiment de 1 à 100 caractères.')
        inspect(raw)
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return launch(raw, choices, building=building.strip(), dataset=file.filename)


@app.post('/api/jobs/example')
def create_example():
    path = ROOT / 'data/examples/horaires/reels/logement_uci_reel_horaire.csv'
    provenance = path.parent / 'manifest.json'
    if not path.exists():
        raise HTTPException(404, 'Données UCI horaires absentes. Exécutez backend/prepare_hourly_examples.py.')
    entries = json.loads(provenance.read_text(encoding='utf-8'))['files'] if provenance.exists() else []
    expected = next((item['sha256'] for item in entries if item['filename'] == path.name), None)
    if not expected or sha256(path) != expected:
        raise HTTPException(409, 'Les données UCI ne correspondent pas à leur provenance.')
    return launch(path.read_bytes(), {}, True,
                  building='Logement UCI', dataset=path.name)


@app.get('/api/jobs/{ident}')
def get_job(ident: str):
    with lock:
        if ident not in jobs:
            raise HTTPException(404, 'Cette analyse n’est plus disponible. Importez de nouveau le CSV.')
        return jobs[ident].copy()


def active_analysis(ident):
    with lock:
        if ident not in analyses:
            raise HTTPException(404, 'La session a expiré ou le serveur a redémarré. Importez de nouveau le CSV.')
        return jobs[ident]['result'], analyses[ident]


class FutureRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    horizon: Literal['1h', '24h', '7d', '30d', '1y']
    exploratory: bool = False


class ClusterRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    algorithm: Literal['kmeans', 'hierarchy'] = 'kmeans'
    k: int | Literal['auto'] = 'auto'
    init: Literal['k-means++', 'random'] = 'k-means++'
    n_init: int = Field(default=20, ge=1, le=50)
    method: Literal['single', 'complete', 'average', 'ward'] = 'ward'


@app.post('/api/analyses/{ident}/forecast')
def future(ident: str, options: FutureRequest):
    _, artifacts = active_analysis(ident)
    try:
        return dict(forecast_session(artifacts, options.horizon, options.exploratory), analysis_id=ident)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post('/api/analyses/{ident}/clustering')
def cluster(ident: str, options: ClusterRequest):
    _, artifacts = active_analysis(ident)
    try:
        result = dict(run_clustering(artifacts['data'], **options.model_dump()), analysis_id=ident)
        with lock:
            artifacts['clustering'] = result
        return result
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get('/api/analyses/{ident}/export')
def export(ident: str, kind: Literal['historical', 'scientific', 'clustering', 'distances'] = 'scientific'):
    result, artifacts = active_analysis(ident)
    value = result
    if kind in ('clustering', 'distances'):
        value = artifacts.get('clustering')
        if value is None:
            raise HTTPException(404, 'Lancez d’abord un regroupement.')
    if kind in ('scientific', 'clustering'):
        return Response(json.dumps(value, ensure_ascii=False, allow_nan=False), media_type='application/json',
                        headers={'Content-Disposition': f'attachment; filename="resultats_{kind}.json"'})
    if kind == 'historical':
        frame = pd.DataFrame(result['forecast']['predictions'] if result['forecast'] else [])
        frame = frame.rename(columns={'origin': 'date_depart', 'target': 'date_prevue', 'actual': 'energie_reelle_wh',
                                      'predicted': 'energie_prevue_wh', 'persistence': 'derniere_energie_wh', 'residual': 'ecart_wh',
                                      'interval_low': 'borne_basse_wh', 'interval_high': 'borne_haute_wh'})
    else:
        dates = [row['date'] for row in value['assignments']]
        frame = pd.DataFrame(squareform(pdist(value['standardized_profiles'])), index=dates, columns=dates)
    return Response(frame.to_csv(index=kind == 'distances'), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{kind}.csv"'})


@app.get('/api/examples')
def examples():
    return catalog()


@app.get('/api/examples/{filename}')
def example_csv(filename: str):
    path = example_path(filename)
    if path is None:
        raise HTTPException(404, 'Exemple introuvable.')
    return FileResponse(path, filename=filename,
                        media_type='application/zip' if filename.endswith('.zip') else 'text/csv; charset=utf-8')
