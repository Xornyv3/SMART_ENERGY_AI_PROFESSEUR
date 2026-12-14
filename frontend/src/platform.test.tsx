/* Fixtures synthétiques de composants ; aucune performance réelle n'est simulée ici. */
import React from 'react';
import {beforeEach, describe, expect, test, vi} from 'vitest';
import {fireEvent, render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Results, {buildChart} from './Results';
import Clustering from './Clustering';
import DataTable from './DataTable';
import {App} from './main';
import {request} from './api';
import type {Analysis, ClusterResult, Future} from './types';

vi.mock('./api', async () => ({...await vi.importActual('./api'), request: vi.fn()}));
vi.mock('recharts', async () => {
  const actual = await vi.importActual<typeof import('recharts')>('recharts');
  return {...actual, ResponsiveContainer: ({children}: {children: React.ReactElement}) => React.cloneElement(children, {width: 800, height: 360} as object)};
});
const metrics = {rmse: 2, mae: 1, r2: .8};
const evaluation = {folds: [], metrics: {regression: metrics, baseline: metrics}, unit: 'Wh / h', evaluated_points: 12};
const analysis: Analysis = {
  analysis_id: 'a'.repeat(32), building: 'Bâtiment de test', dataset: 'test.csv', source: 'simulation', session_only: true,
  summary: {start: '2023-01-01', end: '2023-01-04 23:00:00', rows: 96, complete_days: 4, total_kwh: 10, mean_wh: 30},
  forecast: {predictions: Array.from({length: 4}, (_, i) => ({origin: `2023-01-04 ${19+i}:00:00`, target: `2023-01-04 ${20+i}:00:00`, actual: 20+i, predicted: 21+i, persistence: 20+i, residual: -1})), metrics: {...metrics, baseline_rmse: 3}, periods: {}, threshold_wh: 10},
  capabilities: [{id: '1h', label: 'Prochaine heure', enabled: true, reason: 'Vérification de test', resolution: 'hour', method: 'observed', unit: 'Wh / h', available_rows: 96, required_rows: 72, evaluation}, {id: '1y', label: '1 an (365 jours)', enabled: false, reason: 'Historique insuffisant', resolution: 'day', method: 'annual_calendar', unit: 'kWh / 24 h', available_rows: 4, required_rows: 2190, evaluation: null}],
  warnings: [], alerts: [],
};
const future: Future = {mode: 'future', horizon: '1h', origin: '2023-01-04 23:00:00', resolution: 'hour', unit: 'Wh / h', method: 'observed', predictions: [{target: '2023-01-05 00:00:00', predicted: 30}], history: [{target: '2023-01-04 23:00:00', actual: 28}], total_kwh: .03, last_observed: 28, evaluation, actual_available: false};
const layout = {leaves: [{node: 4, x: 0, height: 1, days: 2, cluster: 0, dates: ['2023-01-01', '2023-01-02']}, {node: 5, x: 1, height: 2, days: 2, cluster: 1, dates: ['2023-01-03', '2023-01-04']}], branches: [{node: 6, left_x: 0, right_x: 1, left_height: 1, right_height: 2, height: 4, days: 4, cluster: null}], cut_height: 3, cut_exact: true, max_height: 4, truncated: true, total_days: 4};
const cluster: ClusterResult = {algorithm: 'hierarchy', method: 'ward', k: 2, silhouette: .5, groups: [{cluster: 0, days: 2, mean_kwh_day: 1, hourly_wh: Array(24).fill(50), peak_hour: 10}, {cluster: 1, days: 2, mean_kwh_day: 2, hourly_wh: Array(24).fill(80), peak_hour: 12}], assignments: Array.from({length: 4}, (_, i) => ({date: `2023-01-0${i+1}`, cluster: i < 2 ? 0 : 1})), sample: {total_days: 4, used_days: 4, reduced: false}, dendrogram: layout, comparisons: ['ward', 'average', 'complete', 'single'].map(method => ({method, dendrogram: layout})), projection: {points: [{x: -2, y: -1, cluster: 0, date: '2023-01-01'}, {x: -1, y: -2, cluster: 0, date: '2023-01-02'}, {x: 1, y: 2, cluster: 1, date: '2023-01-03'}, {x: 2, y: 1, cluster: 1, date: '2023-01-04'}], centers: [{x: -1.5, y: -1.5, cluster: 0}, {x: 1.5, y: 1.5, cluster: 1}], explained_variance: [.7, .3]}, correlation: {labels: ['Nuit', 'Matin', 'Après-midi', 'Soir'], matrix: [[1, .5, 0, -.5], [.5, 1, .2, 0], [0, .2, 1, .3], [-.5, 0, .3, 1]]}};
beforeEach(() => {vi.mocked(request).mockReset(); vi.mocked(request).mockResolvedValue(future);});

describe('Parcours simple', () => {
  test('accueil par étapes, sans cours ni modèle sauvegardé', async () => {
    vi.mocked(request).mockResolvedValue([]);
    render(<App/>);
    expect(screen.getByRole('heading', {name: 'Les étapes du projet'})).toBeTruthy();
    expect(screen.queryByRole('button', {name: /Comprendre/})).toBeNull();
    await userEvent.click(screen.getByRole('button', {name: 'Importer'}));
    expect(screen.getByRole('heading', {name: 'Importer les relevés'})).toBeTruthy();
    expect(screen.queryByRole('button', {name: 'Charger le modèle'})).toBeNull();
    expect(request).not.toHaveBeenCalledWith('/api/models');
  });
  test('import en français et analyse automatique', async () => {
    vi.mocked(request).mockImplementation(async path => {
      if (path === '/api/examples') return [];
      if (path === '/api/inspect') return {columns: ['date_heure', 'consommation_appareils_wh'], preview: [], rows: 576, suggested_mapping: {date: 'date_heure', Appliances: 'consommation_appareils_wh'}, missing_by_column: {}, building: 'Maison', source: 'simulation'};
      if (path === '/api/jobs') return {id: 'job', status: 'queued'};
      if (path === '/api/jobs/job') return {id: 'job', status: 'completed', result: analysis};
      return future;
    });
    const {container} = render(<App/>);
    await userEvent.click(screen.getByRole('button', {name: 'Importer'}));
    await userEvent.upload(container.querySelector('input[type="file"]') as HTMLInputElement, new File(['date_heure,consommation_appareils_wh\n2023-01-01,10'], 'test.csv', {type: 'text/csv'}));
    expect(await screen.findByRole('heading', {name: 'Vérifier les colonnes'})).toBeTruthy();
    expect((screen.getByRole('textbox', {name: 'Nom du bâtiment'}) as HTMLInputElement).value).toBe('Maison');
    await userEvent.click(screen.getByRole('button', {name: 'Analyser le fichier'}));
    expect(await screen.findByRole('heading', {name: 'Prévisions de consommation'}, {timeout: 5000})).toBeTruthy();
    expect(request).toHaveBeenCalledWith('/api/jobs', expect.objectContaining({method: 'POST', body: expect.any(FormData)}));
  });
  test('bibliothèque de CSV et menu mobile', async () => {
    vi.mocked(request).mockResolvedValue([{filename: 'maison_simulee_10_jours_horaire.csv', building: 'Maison', duration: '10 jours', rows: 239, start: '2024-02-11', end: '2024-02-20', source: 'simulation', bytes: 200000}]);
    render(<App/>);
    await userEvent.click(screen.getByRole('button', {name: 'Ouvrir le menu'}));
    expect(screen.getByRole('button', {name: 'Fermer le menu'}).getAttribute('aria-expanded')).toBe('true');
    await userEvent.click(screen.getByRole('button', {name: 'Importer'}));
    expect(await screen.findByRole('link', {name: /Maison/})).toBeTruthy();
    expect(screen.getByRole('link', {name: /Télécharger les cinq/}).getAttribute('href')).toBe('/api/examples/batiments_simules_horaires.zip');
  });
  test('propose les mesures réelles avec leurs sources et sépare les simulations', async () => {
    vi.mocked(request).mockResolvedValue([
      {filename: 'ecole_opsd_reelle_horaire.csv', building: 'École réelle', duration: '17.8 jours', rows: 427, start: '2016-09-17', end: '2016-10-05', source: 'real', provider: 'OPSD / CoSSMic', source_url: 'https://data.open-power-system-data.org/household_data/2020-04-15/', bytes: 80000},
      {filename: 'maison_simulee_10_jours_horaire.csv', building: 'Maison simulée', duration: '10 jours', rows: 239, start: '2024-02-11', end: '2024-02-20', source: 'simulation', bytes: 200000},
    ]);
    render(<App/>);
    await userEvent.click(screen.getByRole('button', {name: 'Importer'}));
    expect(await screen.findByRole('heading', {name: 'Historiques de bâtiments réels'})).toBeTruthy();
    expect(screen.getByRole('link', {name: 'Télécharger les CSV réels'}).getAttribute('href')).toBe('/api/examples/batiments_reels_horaires.zip');
    expect(screen.getByRole('link', {name: /Source OPSD/}).getAttribute('href')).toBe('https://data.open-power-system-data.org/household_data/2020-04-15/');
    expect(screen.getByText('Simulations pour tester l’import').closest('details')?.open).toBe(false);
    expect(screen.getByRole('link', {name: /École réelle/}).textContent).not.toMatch(/simulé/);
  });
});

describe('Prévisions', () => {
  test('la barre horizontale parcourt les observations et atteint les prévisions', async () => {
    const base = Date.parse('2023-01-01T00:00:00Z');
    const stamp = (i: number) => new Date(base + i*3600000).toISOString().replace('T', ' ').slice(0, 19);
    const predictions = Array.from({length: 600}, (_, i) => ({origin: stamp(i-1), target: stamp(i), actual: i+10, predicted: i+11, persistence: i+10, residual: -1}));
    const longAnalysis: Analysis = {...analysis, summary: {...analysis.summary, end: stamp(599)}, forecast: {...analysis.forecast!, predictions}};
    const longFuture: Future = {...future, origin: stamp(599), predictions: [{target: stamp(600), predicted: 612}]};
    vi.mocked(request).mockResolvedValue(longFuture);
    const {container} = render(<Results data={longAnalysis} go={vi.fn()}/>);
    const region = await screen.findByRole('region', {name: 'Défilement horizontal du graphique'});
    await waitFor(() => expect(container.querySelector('[data-future-end]')?.getAttribute('data-future-end')).toBe(stamp(600)));
    const chart = container.querySelector('[data-mode="combined"]')!;
    expect(chart.getAttribute('data-visible-start')).toBe(stamp(0));
    expect(chart.getAttribute('data-visible-count')).toBe('145');
    fireEvent.scroll(region, {target: {scrollLeft: 100 * 800 / 144}});
    expect(chart.getAttribute('data-visible-start')).toBe(stamp(100));
    expect(chart.getAttribute('data-visible-end')).toBe(stamp(244));
    fireEvent.scroll(region, {target: {scrollLeft: 456 * 800 / 144}});
    expect(chart.getAttribute('data-visible-start')).toBe(stamp(456));
    expect(chart.getAttribute('data-visible-end')).toBe(stamp(600));
    expect(screen.getByText('Fin du test')).toBeTruthy();
    fireEvent.scroll(region, {target: {scrollLeft: 0}});
    expect(chart.getAttribute('data-visible-start')).toBe(stamp(0));
    expect(screen.queryByRole('slider')).toBeNull();
  });
  test('un petit fichier tient dans la zone du graphique', async () => {
    render(<Results data={analysis} go={vi.fn()}/>);
    await screen.findByText('Fin du test');
    expect(screen.queryByRole('slider')).toBeNull();
    expect(screen.getByRole('region', {name: 'Défilement horizontal du graphique'})).toBeTruthy();
  });
  test('affiche le test même si le futur est indisponible', () => {
    const unavailable: Analysis = {...analysis, capabilities: analysis.capabilities.map(c => ({...c, enabled: false, reason: 'Historique insuffisant'}))};
    const {container} = render(<Results data={unavailable} go={vi.fn()}/>);
    expect(container.querySelector('[data-mode="combined"]')).toBeTruthy();
    expect(container.querySelector('[data-future-end=""]')).toBeTruthy();
    expect(screen.getAllByText(/Historique insuffisant/).length).toBeGreaterThan(0);
    expect(request).not.toHaveBeenCalled();
  });
  test('affiche la prévision exploratoire avec son avertissement', async () => {
    const preview: Analysis = {...analysis, capabilities: analysis.capabilities.map(c => ({...c, enabled: false, preview_available: c.id === '1h', reason: 'La prévision simple fait mieux.'}))};
    vi.mocked(request).mockResolvedValue({...future, quality: 'exploratory'});
    const {container} = render(<Results data={preview} go={vi.fn()}/>);
    expect(await screen.findByRole('note')).toBeTruthy();
    expect(request).toHaveBeenCalledWith(`/api/analyses/${analysis.analysis_id}/forecast`, expect.objectContaining({body: '{"horizon":"1h","exploratory":true}'}));
    expect(container.querySelector('[data-mode="combined"]')).toBeTruthy();
    expect(screen.getByText('Consommation estimée à examiner')).toBeTruthy();
  });
  test('affiche les deux courbes du test et la suite future', async () => {
    const {container} = render(<Results data={analysis} go={vi.fn()}/>);
    expect(await screen.findByRole('heading', {name: 'Test et prévision future'})).toBeTruthy();
    expect(screen.getByText('Erreur moyenne sur le test (MAE)')).toBeTruthy();
    await screen.findByText('Fin du test');
    expect(container.querySelectorAll('.central-chart .recharts-line').length).toBe(5);
    expect(screen.queryByText(/descente de gradient/i)).toBeNull();
    const button = screen.getByRole('button', {name: 'Prévisions du test et du futur'});
    await userEvent.click(button);
    expect(button.getAttribute('aria-pressed')).toBe('false');
  });
  test('frontière future et durées insuffisantes désactivées', async () => {
    const {container} = render(<Results data={analysis} go={vi.fn()}/>);
    expect(await screen.findByText('Fin du test')).toBeTruthy();
    expect(container.querySelector('[data-mode="combined"]')?.getAttribute('data-start')).toBe('2023-01-04 20:00:00');
    expect(container.querySelector('[data-mode="combined"]')?.getAttribute('data-test-end')).toBe('2023-01-04 23:00:00');
    expect(container.querySelector('[data-mode="combined"]')?.getAttribute('data-future-end')).toBe('2023-01-05 00:00:00');
    expect(container.querySelectorAll('.recharts-line-dots circle').length).toBeGreaterThan(0);
    expect((screen.getByRole('option', {name: /1 an/}) as HTMLOptionElement).disabled).toBe(true);
    expect(screen.getByText(/Prévision future jusqu’au 05\/01\/2023 00:00/)).toBeTruthy();
  });
  test('les blocs journaliers ignorent le début partiel et additionnent exactement les valeurs du test', () => {
    const base = Date.parse('2023-01-01T00:00:00Z');
    const predictions = Array.from({length: 50}, (_, i) => ({origin: new Date(base+(i-1)*3600000).toISOString().replace('T', ' ').slice(0, 19), target: new Date(base+i*3600000).toISOString().replace('T', ' ').slice(0, 19), actual: i, predicted: i*2, persistence: i, residual: -i}));
    const origin = predictions.at(-1)!.target;
    const next = new Date(base+(49+24)*3600000).toISOString().replace('T', ' ').slice(0, 19);
    const dayFuture: Future = {...future, horizon: '7d', origin, resolution: 'day', unit: 'kWh / 24 h', predictions: [{target: next, predicted: 31}]};
    const chart = buildChart(predictions, dayFuture, true);
    expect(chart[0].target).toBe(predictions[0].target);
    expect(chart[0].actual).toBeUndefined();
    expect(chart[1].actual).toBeCloseTo(predictions.slice(2,26).reduce((sum, p) => sum+p.actual, 0)/1000);
    expect(chart[2].predicted).toBeCloseTo(predictions.slice(26,50).reduce((sum, p) => sum+p.predicted, 0)/1000);
    expect(chart[2].future).toBe(chart[2].predicted);
    expect(chart[3].target).toBe(next);
    expect(chart[3].future).toBe(31);
    expect(chart[3].actual).toBeUndefined();
  });
  test('session expirée signalée', async () => {
    vi.mocked(request).mockRejectedValue(new Error('La session a expiré.'));
    render(<Results data={analysis} go={vi.fn()}/>);
    expect(await screen.findByRole('alert')).toBeTruthy();
    expect(screen.getByText('La session a expiré.')).toBeTruthy();
  });
});

describe('Représentations des journées', () => {
  test('nuage de points et centres réels fournis par le backend', async () => {
    vi.mocked(request).mockResolvedValue({...cluster, algorithm: 'kmeans'});
    const {container} = render(<Clustering data={analysis}/>);
    await userEvent.click(screen.getByRole('button', {name: 'Afficher les groupes'}));
    expect(await screen.findByRole('img', {name: /Nuage de points/})).toBeTruthy();
    expect(container.querySelectorAll('[data-center]').length).toBe(2);
    expect(screen.queryByText(/minimise/)).toBeNull();
  });
  test('quatre dendrogrammes, coupe et matrice de corrélation', async () => {
    vi.mocked(request).mockResolvedValue(cluster);
    const {container} = render(<Clustering data={analysis}/>);
    await userEvent.selectOptions(screen.getByRole('combobox', {name: 'Regroupement'}), 'hierarchy');
    await userEvent.selectOptions(screen.getByRole('combobox', {name: 'Nombre de groupes'}), '2');
    await userEvent.click(screen.getByRole('button', {name: 'Afficher les groupes'}));
    await waitFor(() => expect(screen.getAllByRole('img', {name: /Dendrogramme/}).length).toBe(4));
    expect(container.querySelectorAll('[data-cut-height="3"]').length).toBe(4);
    await userEvent.click(screen.getAllByRole('button', {name: /Fusion 6/})[0]);
    expect(screen.getByText(/Fusion de 4 journées/)).toBeTruthy();
    await userEvent.click(screen.getByRole('button', {name: 'Corrélations'}));
    expect(screen.getByRole('img', {name: /Matrice de corrélation/})).toBeTruthy();
  });
  test('tableau des affectations paginé', async () => {
    render(<DataTable rows={Array.from({length: 30}, (_, i) => ({name: `Journée ${i+1}`}))} columns={[{key: 'name', label: 'Date'}]}/>);
    expect(screen.queryByText('Journée 13')).toBeNull();
    await userEvent.click(screen.getByRole('button', {name: 'Suivant'}));
    expect(screen.getByText('Journée 13')).toBeTruthy();
  });
});
