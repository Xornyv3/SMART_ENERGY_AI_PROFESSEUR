import {useEffect, useLayoutEffect, useMemo, useRef, useState} from 'react';
import {motion, useReducedMotion} from 'framer-motion';
import {CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis} from 'recharts';
import type {Analysis, Future, Page, Prediction} from './types';
import {dateTime, downloadJson, errorText, number, request} from './api';
import './workspace.css';

type ChartPoint = {time: number; target: string; actual?: number; predicted?: number; intervalLow?: number; intervalHigh?: number; future?: number};

// Les dates sans fuseau sont traitées comme des valeurs de calendrier, sans décalage local.
function timeValue(value: string) {
  return Date.parse(value.replace(' ', 'T') + 'Z');
}
function tickDate(value: number) {
  return dateTime(new Date(value).toISOString()).replace(' ', '\n');
}

/** Les blocs de 24 h sont alignés à la dernière mesure, comme les prévisions journalières. */
export function buildChart(predictions: Prediction[], future: Future | null, daily: boolean): ChartPoint[] {
  if (!predictions.length) return [];
  const points: ChartPoint[] = [];
  const first = predictions[0];
  if (daily) {
    // Le point initial fixe l'étendue du test ; il ne prétend pas représenter une journée entière.
    points.push({time: timeValue(first.target), target: first.target});
    const offset = predictions.length % 24;
    for (let i = offset; i + 24 <= predictions.length; i += 24) {
      const block = predictions.slice(i, i + 24);
      const target = block[23].target;
      const point = {time: timeValue(target), target,
        actual: block.reduce((sum, row) => sum + row.actual, 0) / 1000,
        predicted: block.reduce((sum, row) => sum + row.predicted, 0) / 1000,
        intervalLow: block.every(row => row.interval_low !== undefined) ? block.reduce((sum, row) => sum + (row.interval_low || 0), 0) / 1000 : undefined,
        intervalHigh: block.every(row => row.interval_high !== undefined) ? block.reduce((sum, row) => sum + (row.interval_high || 0), 0) / 1000 : undefined};
      if (point.time === points[0].time) points[0] = point;
      else points.push(point);
    }
  } else {
    for (const row of predictions) points.push({time: timeValue(row.target), target: row.target, actual: row.actual, predicted: row.predicted, intervalLow: row.interval_low, intervalHigh: row.interval_high});
  }
  if (future?.predictions.length) {
    const last = points.at(-1);
    if (last && last.target === future.origin && last.predicted !== undefined) last.future = last.predicted;
    for (const row of future.predictions) points.push({time: timeValue(row.target), target: row.target, future: row.predicted});
  }
  return points;
}

export default function Results({data, go}: {data: Analysis; go: (page: Page) => void}) {
  const reducedMotion = useReducedMotion();
  const [horizon, setHorizon] = useState(data.capabilities.find(c => c.enabled || c.preview_available)?.id || '1h');
  const [future, setFuture] = useState<Future | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [showActual, setShowActual] = useState(true), [showPrediction, setShowPrediction] = useState(true);
  const [windowStart, setWindowStart] = useState(0);
  const [viewportWidth, setViewportWidth] = useState(800);
  const scrollRef = useRef<HTMLDivElement>(null);
  const capability = data.capabilities.find(c => c.id === horizon), forecast = data.forecast;
  const exploratory = !!capability?.preview_available && !capability.enabled;
  const currentFuture = future?.horizon === horizon ? future : null;
  useEffect(() => {
    setFuture(null); setError(''); setBusy(false);
    if (!capability?.enabled && !capability?.preview_available) return;
    const controller = new AbortController(); setBusy(true);
    request<Future>(`/api/analyses/${data.analysis_id}/forecast`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(exploratory ? {horizon, exploratory: true} : {horizon}), signal: controller.signal})
      .then(value => {if (!controller.signal.aborted) setFuture(value);})
      .catch(err => {if (!controller.signal.aborted) setError(errorText(err));})
      .finally(() => {if (!controller.signal.aborted) setBusy(false);});
    return () => controller.abort();
  }, [horizon, capability?.enabled, capability?.preview_available, exploratory, data.analysis_id]);
  const daily = capability?.resolution === 'day';
  const fullChart = useMemo(() => buildChart(forecast?.predictions || [], currentFuture, daily), [forecast, currentFuture, daily]);
  const windowSize = daily ? 31 : 145;
  const maxStart = Math.max(0, fullChart.length - windowSize);
  const firstIndex = Math.min(maxStart, Math.max(0, windowStart));
  const pixelsPerPoint = viewportWidth / (windowSize - 1);
  const contentWidth = viewportWidth + maxStart * pixelsPerPoint;
  useLayoutEffect(() => {
    const node = scrollRef.current;
    if (!node) return;
    const measure = () => {if (node.clientWidth > 0) setViewportWidth(node.clientWidth);};
    measure();
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => observer.disconnect();
  }, [forecast]);
  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollLeft = 0;
    setWindowStart(0);
  }, [horizon, data.analysis_id]);
  const chart = useMemo(() => fullChart.slice(firstIndex, firstIndex + windowSize), [fullChart, firstIndex, windowSize]);
  const start = forecast?.predictions[0]?.target, endTest = forecast?.predictions.at(-1)?.target;
  const endFuture = currentFuture?.predictions.at(-1)?.target;
  const firstTime = chart[0]?.time, lastTime = chart.at(-1)?.time;
  const originTime = endTest ? timeValue(endTest) : undefined;
  const axisTicks = firstTime !== undefined && lastTime !== undefined
    ? [...new Set([firstTime, ...(originTime && originTime > firstTime && originTime < lastTime ? [originTime] : []), lastTime])]
    : undefined;
  const unit = daily ? 'kWh / 24 h' : 'Wh / h';
  const short = horizon === '1h';
  const estimate = short ? currentFuture?.predictions[0]?.predicted : currentFuture?.total_kwh;
  const partial = daily ? (forecast?.predictions.length || 0) % 24 : 0;
  const baseline = capability?.method === 'observed' ? 'la dernière mesure connue' : 'la semaine précédente';
  return <motion.div className="energy-workspace" initial={reducedMotion ? false : {opacity: 0, y: 8}} animate={{opacity: 1, y: 0}} transition={{duration: .25}}>
    <div className="workspace-heading"><div><p>Évolution dans le temps</p><h1>Prévisions de consommation</h1><p>{data.building} — {data.dataset}</p></div><button className="inline-link" onClick={() => go('analyser')}>Importer un autre fichier</button></div>
    <div className="dataset-strip"><span>{number(data.summary.rows, 0)} mesures</span><span>Dernière date : <b>{dateTime(data.summary.end)}</b></span><span>{data.source === 'simulation' ? 'Données simulées de test' : data.source === 'UCI' ? 'Données réelles UCI' : data.source === 'real' ? `Mesures réelles ${data.provenance?.provider || ''}` : 'Votre historique'}</span></div>
    {data.provenance && <p className="measurement-scope">{data.provenance.measurement_scope} Horodatages : {data.provenance.time_basis}.{data.provenance.source_url && <> <a href={data.provenance.source_url} target="_blank" rel="noreferrer">Consulter la source</a></>}</p>}
    <section className="panel forecast-studio"><div className="studio-toolbar"><label>Durée à prévoir<select value={horizon} onChange={e => setHorizon(e.target.value)}>{data.capabilities.map(c => <option key={c.id} value={c.id} disabled={!c.enabled && !c.preview_available}>{c.label}{c.preview_available ? ' (estimation à examiner)' : !c.enabled ? ' (indisponible)' : ''}</option>)}</select></label></div>
      <div className="chart-heading"><div><h2>Test et prévision future</h2><p>Les mesures et les prévisions sont comparées sur toute la période de test. Après la fin du fichier, la courbe pointillée montre les estimations futures.</p></div><span className="chart-unit">{unit}</span></div>
      <div className="chart-legend"><button aria-pressed={showActual} className={showActual ? '' : 'muted'} onClick={() => setShowActual(!showActual)}><span style={{background: '#e6d9ee'}}/>Mesures du test</button><button aria-pressed={showPrediction} className={showPrediction ? '' : 'muted'} onClick={() => setShowPrediction(!showPrediction)}><span style={{background: '#c59bef'}}/>Prévisions du test et du futur</button></div>
      {exploratory && currentFuture && <p className="forecast-limitation" role="note">Sur les essais historiques, la régression a une erreur RMSE de {number(capability?.evaluation?.metrics.regression.rmse)} {unit}, contre {number(capability?.evaluation?.metrics.baseline.rmse)} {unit} en utilisant {baseline}. La prévision future reste à interpréter avec prudence.</p>}
      {busy && <p role="status">Calcul de la prévision future…</p>}
      {error && <div className="feedback error" role="alert">{error}</div>}
      {chart.length ? <div ref={scrollRef} className="chart-scroll" role="region" aria-label="Défilement horizontal du graphique" tabIndex={0} onScroll={e => setWindowStart(Math.min(maxStart, Math.round(e.currentTarget.scrollLeft / pixelsPerPoint)))}><div className="chart-scroll-track" style={{width: contentWidth}}><div className="central-chart" style={{width: viewportWidth}} data-mode="combined" data-start={start} data-test-end={endTest} data-future-end={endFuture || ''} data-visible-start={chart[0]?.target} data-visible-end={chart.at(-1)?.target} data-visible-count={chart.length}><ResponsiveContainer width="100%" height="100%"><LineChart key={`${horizon}-${firstIndex}`} data={chart} margin={{top: 24, right: 80, left: 0, bottom: 18}}>
        <CartesianGrid strokeDasharray="3 6" vertical={false}/><XAxis dataKey="time" type="number" scale="time" domain={['dataMin', 'dataMax']} ticks={axisTicks} tickFormatter={tickDate} tick={{fontSize: 11}} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={40}/><YAxis width={70} tick={{fontSize: 11}} tickLine={false} axisLine={false}/>
        <Tooltip labelFormatter={v => dateTime(new Date(Number(v)).toISOString())} formatter={(v: number, name: string) => [`${number(v)} ${unit}`, name === 'actual' ? 'Mesure du test' : name === 'predicted' ? 'Prévision du test' : 'Prévision future']} contentStyle={{background: '#291b35', border: '1px solid #6c547e', borderRadius: 12}}/>
        {originTime !== undefined && currentFuture && firstTime !== undefined && lastTime !== undefined && originTime >= firstTime && originTime <= lastTime && <ReferenceLine x={originTime} stroke="#cfc0db" strokeDasharray="4 5" label={{value: 'Fin du test', position: 'insideTopLeft', fill: '#e4d9ee', fontSize: 11}}/>}
        <Line type="linear" dataKey="actual" hide={!showActual} stroke="#e6d9ee" strokeWidth={1.6} dot={false} connectNulls={false} isAnimationActive={false}/>
        <Line type="linear" dataKey="predicted" hide={!showPrediction} stroke="#c59bef" strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false}/>
        <Line type="linear" dataKey="intervalLow" hide={!showPrediction} stroke="#8f7a9e" strokeWidth={1} strokeDasharray="3 5" dot={false} connectNulls={false} isAnimationActive={false}/>
        <Line type="linear" dataKey="intervalHigh" hide={!showPrediction} stroke="#8f7a9e" strokeWidth={1} strokeDasharray="3 5" dot={false} connectNulls={false} isAnimationActive={false}/>
        <Line type="linear" dataKey="future" hide={!showPrediction} stroke="#c59bef" strokeWidth={2.5} strokeDasharray="6 3" dot={currentFuture?.predictions.length === 1 ? {r: 4} : false} connectNulls={false} isAnimationActive={false}/>
      </LineChart></ResponsiveContainer></div></div></div> : <div className="chart-placeholder">Il faut au moins 50 mesures pour afficher le test.</div>}
      {maxStart > 0 && <p className="chart-scroll-dates" aria-live="polite">Période affichée : du {dateTime(chart[0]?.target || '')} au {dateTime(chart.at(-1)?.target || '')}. Déplacez la barre horizontale sous le graphique pour parcourir les données.</p>}
      {chart.length > 0 && <p className="chart-caption">Test complet : du {dateTime(start || '')} au {dateTime(endTest || '')}. {endFuture ? `Prévision future jusqu’au ${dateTime(endFuture)}.` : capability?.reason || 'Prévision future indisponible.'} {daily ? `Les valeurs affichées sont des sommes en kWh sur des blocs complets de 24 h, alignés sur la fin du CSV.${partial ? ` Les ${number(partial, 0)} premières mesures du test forment un bloc incomplet : elles ne sont pas tracées en somme journalière.` : ''}` : ''}</p>}
      {daily && currentFuture && <p className="chart-caption">Pour cette durée, la régression utilise le jour de la semaine. Elle ne reprend pas les pics récents : les valeurs futures peuvent donc être plus régulières.</p>}
      {currentFuture && <p className="chart-caption">Les coefficients du modèle sont réajustés sur les relevés disponibles pour prévoir après le fichier. Le trait pointillé relie la fin du test à la première estimation future ; il ne crée aucune mesure intermédiaire.</p>}
    </section>
    <div className="forecast-summary"><article className="panel"><span>{!currentFuture ? 'Aucune prévision future affichée' : exploratory ? 'Consommation estimée à examiner' : 'Consommation prévue'}</span><div className="paired-values"><p><b>{number(estimate)}</b> {short ? 'Wh' : 'kWh'}</p></div><p>{short && currentFuture ? `Pour le ${dateTime(currentFuture.predictions[0]?.target || '')}` : capability?.label}</p></article>
      <article className="panel"><span>Erreur moyenne sur le test (MAE)</span><div className="paired-values"><p><b>{number(forecast?.metrics.mae)}</b> Wh / h</p></div><p>{forecast ? `RMSE : ${number(forecast.metrics.rmse)} Wh / h. R² : ${number(forecast.metrics.r2, 3)}.${forecast.uncertainty ? ` Couverture descriptive : ${number(forecast.uncertainty.test_interval_coverage * 100, 1)} % du test.` : ''}` : 'Test indisponible.'}</p></article></div>
    {forecast && <details className="panel advanced-section"><summary>Périodes d’apprentissage et de test</summary><p>Le modèle du test est ajusté sur la période d’apprentissage. Pour prévoir après le fichier, la régression est réajustée sur toutes les mesures disponibles.</p><div className="table-wrap"><table><thead><tr><th>Période</th><th>Début des mesures cibles</th><th>Fin des mesures cibles</th><th>Nombre</th></tr></thead><tbody>{Object.entries(forecast.periods).map(([name, period]) => <tr key={name}><td>{name === 'train' ? 'Apprentissage' : name === 'calibration' ? 'Calibration des alertes' : 'Test affiché'}</td><td>{dateTime(period.target_start || period.origin_start)}</td><td>{dateTime(period.target_end)}</td><td>{number(period.rows, 0)}</td></tr>)}</tbody></table></div></details>}
    <details className="panel advanced-section"><summary>Durées disponibles pour ce fichier</summary><div className="horizon-list">{data.capabilities.map(c => <div key={c.id}><b>{c.label} : {c.enabled ? 'disponible' : c.preview_available ? 'estimation exploratoire consultable' : 'indisponible'}</b><span>{c.reason}</span></div>)}</div></details>
    <details className="panel advanced-section"><summary>Exporter les résultats</summary><div className="export-actions"><a href={`/api/analyses/${data.analysis_id}/export?kind=historical`}>Mesures et prévisions CSV du test</a><a href={`/api/analyses/${data.analysis_id}/export?kind=scientific`}>Analyse complète JSON</a>{currentFuture && <button onClick={() => downloadJson(currentFuture, `prevision_${horizon}.json`)}>Prévision future JSON</button>}</div></details>
  </motion.div>;
}
