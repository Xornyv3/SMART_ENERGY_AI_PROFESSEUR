import React, {Suspense, lazy, useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Home, Upload, LayoutDashboard, ArrowRight, ArrowUpRight, CircleAlert, LoaderCircle, Menu, X, ChartNoAxesCombined} from 'lucide-react';
import HomePage from './Home';
import type {Analysis, ExampleFile, Page} from './types';
import {request, errorText, number, dateTime} from './api';
import './style.css';
import './ambiance.css';
import './workspace.css';

const Results = lazy(() => import('./Results'));
const Clustering = lazy(() => import('./Clustering'));
type Inspection = {columns: string[]; column_labels?: Record<string, string>; preview: Record<string, unknown>[]; rows: number; suggested_mapping: Record<string, string>; missing_by_column: Record<string, number>; building: string; source: string};
type Job = {id: string; status: string; progress: number; message: string; error?: string; result?: Analysis};
const navigation: [Page, string, React.ElementType][] = [
  ['accueil', 'Accueil', Home], ['analyser', 'Importer', Upload],
  ['resultats', 'Prévisions', LayoutDashboard], ['clustering', 'Journées', ChartNoAxesCombined],
];

export function App() {
  const [page, setPage] = useState<Page>('accueil'), [menu, setMenu] = useState(false);
  const [file, setFile] = useState<File | null>(null), [inspection, setInspection] = useState<Inspection | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({}), [building, setBuilding] = useState('Mon bâtiment');
  const [job, setJob] = useState<Job | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [results, setResults] = useState<Analysis | null>(null), [examples, setExamples] = useState<ExampleFile[]>([]);
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null), analysisVersion = useRef(0);
  const working = busy || !!job && ['queued', 'running'].includes(job.status);
  const realExamples = examples.filter(example => example.source === 'real');
  const simulatedExamples = examples.filter(example => example.source === 'simulation');
  const go = (destination: Page) => {
    setPage(destination); setMenu(false);
    window.scrollTo({top: 0, behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
  };
  useEffect(() => {request<ExampleFile[]>('/api/examples').then(setExamples).catch(() => {});}, []);
  useEffect(() => {
    if (!job || !['queued', 'running'].includes(job.status)) return;
    const version = analysisVersion.current, controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const next = await request<Job>(`/api/jobs/${job.id}`, {signal: controller.signal});
        if (controller.signal.aborted || version !== analysisVersion.current) return;
        setJob(next);
        if (next.status === 'completed' && next.result) {setResults(next.result); go('resultats');}
      } catch (err) {
        if (!controller.signal.aborted && version === analysisVersion.current)
          setJob({...job, status: 'failed', error: `Suivi interrompu : ${errorText(err)}`});
      }
    }, 900);
    return () => {controller.abort(); clearTimeout(timer);};
  }, [job]);
  const inspect = async (selected: File) => {
    const version = ++analysisVersion.current;
    setJob(null); setResults(null); setError(''); setInspection(null); setMapping({}); setFile(selected); setBusy(true);
    try {
      const form = new FormData(); form.append('file', selected);
      const response = await request<Inspection>('/api/inspect', {method: 'POST', body: form});
      if (version !== analysisVersion.current) return;
      setInspection(response); setMapping(response.suggested_mapping);
      setBuilding(response.building || selected.name.replace(/\.csv$/i, '').replaceAll('_', ' ').slice(0, 100));
    } catch (err) {if (version === analysisVersion.current) setError(errorText(err));}
    finally {if (version === analysisVersion.current) setBusy(false);}
  };
  const run = async (example = false) => {
    const version = ++analysisVersion.current;
    setJob(null); setResults(null); setBusy(true); setError('');
    try {
      let next: Job;
      if (example) next = await request<Job>('/api/jobs/example', {method: 'POST'});
      else {
        if (!file) throw new Error('Choisissez d’abord un fichier CSV.');
        const form = new FormData(); form.append('file', file); form.append('mapping', JSON.stringify(mapping)); form.append('building', building);
        next = await request<Job>('/api/jobs', {method: 'POST', body: form});
      }
      if (version === analysisVersion.current) setJob(next);
    } catch (err) {if (version === analysisVersion.current) setError(errorText(err));}
    finally {if (version === analysisVersion.current) setBusy(false);}
  };
  return <Suspense fallback={<main className="content"><p role="status">Chargement…</p></main>}>
    <header className="topbar"><div className="nav-wrap"><button className="logo" onClick={() => go('accueil')} aria-label="Smart Energy AI, accueil"><span className="logo-icon"><img src="/assets/smart-energy-mark.svg" alt="" width="42" height="42"/></span><span>smart energy<span className="logo-ai"> ai</span></span></button>
      <nav className={menu ? 'main-nav open' : 'main-nav'} aria-label="Navigation principale"><div className="nav-caption">LE PROJET</div>{navigation.map(([destination, label, Icon]) => <button key={destination} className={page === destination ? 'active' : ''} aria-label={label} aria-current={page === destination ? 'page' : undefined} onClick={() => go(destination)}><Icon size={19} strokeWidth={1.8}/><span>{label}</span></button>)}</nav>
      <button className="nav-cta" onClick={() => go('analyser')}>Importer un fichier <ArrowRight size={16}/></button><button className="menu-toggle" aria-label={menu ? 'Fermer le menu' : 'Ouvrir le menu'} aria-expanded={menu} onClick={() => setMenu(!menu)}>{menu ? <X/> : <Menu/>}</button>
    </div></header>
    {page === 'accueil' && <HomePage go={go}/>}
    {page === 'analyser' && <main className="content fade"><div className="page-intro"><h1>Importer les relevés</h1><p>Choisissez un CSV horaire. Les résultats restent disponibles pendant la session.</p></div>
      <div className="analyze-grid"><section className="panel upload-panel"><div className="dropzone" onDragOver={e => {e.preventDefault(); setDrag(true);}} onDragLeave={() => setDrag(false)} data-dragging={drag} onDrop={e => {e.preventDefault(); setDrag(false); if (!working && e.dataTransfer.files[0]) inspect(e.dataTransfer.files[0]);}}>
        <span className="upload-format">CSV</span><h3>{file?.name || 'Déposez votre fichier ici'}</h3><button className="btn outline" disabled={working} onClick={() => input.current?.click()}>Choisir un fichier</button><input ref={input} type="file" accept=".csv,text/csv" hidden onChange={e => {const selected = e.currentTarget.files?.[0]; e.currentTarget.value = ''; if (selected) inspect(selected);}}/><small>UTF-8. Jusqu’à 20 Mo.</small>
      </div><label className="building-field">Nom du bâtiment<input maxLength={100} value={building} onChange={e => setBuilding(e.target.value)}/></label><div className="upload-foot"><div><strong>Essayer avec des mesures réelles</strong><p>Relevés des appareils d’un logement UCI.</p></div><button className="inline-link" disabled={working} onClick={() => run(true)}>Utiliser UCI <ArrowRight size={16}/></button></div></section>
      <aside className="side-info"><h3>Deux colonnes indispensables</h3><div className="requirement"><div><strong>Date et heure</strong><small>Une mesure par heure, sans trou, à une heure exacte.</small></div></div><div className="requirement"><div><strong>Énergie consommée</strong><small>Énergie de chaque heure en Wh. Indiquez si le compteur mesure les appareils, le bâtiment ou l’import du réseau.</small></div></div><p>La régression est recalculée à partir de chaque fichier.</p></aside></div>
      {(error || job?.status === 'failed') && <div className="feedback error" role="alert"><CircleAlert size={19}/><span>{error || job?.error || job?.message}</span></div>}
      {inspection && <section className="panel inspection"><h2>Vérifier les colonnes</h2><p>{number(inspection.rows, 0)} mesures reçues.{inspection.source === 'simulation' && ' Ce fichier contient des données simulées.'}</p><div className="mapping"><label>Date et heure<select value={mapping.date || ''} onChange={e => setMapping({...mapping, date: e.target.value})}><option value="">Choisir une colonne</option>{inspection.columns.map(c => <option key={c} value={c}>{inspection.column_labels?.[c] || c}</option>)}</select></label><label>Consommation (Wh)<select value={mapping.Appliances || ''} onChange={e => setMapping({...mapping, Appliances: e.target.value})}><option value="">Choisir une colonne</option>{inspection.columns.map(c => <option key={c} value={c}>{inspection.column_labels?.[c] || c}</option>)}</select></label></div>
        <p className="side-note">Valeurs manquantes : date {number(inspection.missing_by_column[mapping.date] || 0, 0)}, consommation {number(inspection.missing_by_column[mapping.Appliances] || 0, 0)}.</p><details><summary>Aperçu du fichier</summary><div className="table-wrap"><table><thead><tr>{inspection.columns.map(c => <th key={c}>{inspection.column_labels?.[c] || c}</th>)}</tr></thead><tbody>{inspection.preview.map((row, i) => <tr key={i}>{inspection.columns.map(c => <td key={c}>{String(row[c] ?? '—')}</td>)}</tr>)}</tbody></table></div></details>
        <div className="actions"><button className="btn primary" disabled={working || !mapping.date || !mapping.Appliances || !building.trim()} onClick={() => run()}>Analyser le fichier <ArrowRight size={16}/></button></div></section>}
      {working && <div className="progress-box" role="status"><LoaderCircle className="spin" size={20}/><div><strong>Analyse des relevés</strong><p>{job?.message || 'Vérification du fichier…'}</p><progress max="100" value={job?.progress || 0}/></div></div>}
      {!!realExamples.length && <section className="panel example-library"><div className="workspace-heading"><div><h2>Historiques de bâtiments réels</h2><p>Mesures UCI et Open Power System Data, préparées au pas d’une heure.</p></div><a className="inline-link" href="/api/examples/batiments_reels_horaires.zip" download>Télécharger les CSV réels</a></div><div className="example-list">{realExamples.map(example => <a key={example.filename} href={`/api/examples/${example.filename}`} download><b>{example.building}</b><span>{example.duration}</span><small>{dateTime(example.start).slice(0, 10)} au {dateTime(example.end).slice(0, 10)}</small><span>{example.provider} ({number(example.bytes/1024/1024, 1)} Mo)</span></a>)}</div><p className="side-note">Les compteurs OPSD mesurent l’import du réseau. Ils ne représentent pas toute la consommation lorsque le bâtiment produit de l’électricité. Les dates sont en UTC. Seules des séquences continues sans interpolation déclarée pour ces compteurs sont retenues.</p><div className="example-sources">{Array.from(new Map(realExamples.filter(e => e.source_url).map(e => [e.source_url!, e])).values()).map(example => <a key={example.source_url} href={example.source_url} target="_blank" rel="noreferrer">Source {example.provider} <ArrowUpRight size={14}/></a>)}</div></section>}
      {!!simulatedExamples.length && <details className="panel example-library"><summary>Simulations pour tester l’import</summary><div className="workspace-heading"><p>Bâtiments fictifs. Ces fichiers ne servent pas à annoncer des performances sur des mesures réelles.</p><a className="inline-link" href="/api/examples/batiments_simules_horaires.zip" download>Télécharger les cinq fichiers simulés</a></div><div className="example-list">{simulatedExamples.map(example => <a key={example.filename} href={`/api/examples/${example.filename}`} download><b>{example.building}</b><span>{example.duration}</span><small>{dateTime(example.start).slice(0, 10)} au {dateTime(example.end).slice(0, 10)}</small><span>CSV simulé ({number(example.bytes/1024/1024, 1)} Mo)</span></a>)}</div></details>}
    </main>}
    {(page === 'resultats' || page === 'clustering') && <main className="content fade">{results ? page === 'resultats' ? <Results key={results.analysis_id} data={results} go={go}/> : <Clustering key={results.analysis_id} data={results}/> : <div className="empty"><p>{page === 'resultats' ? 'Prévisions' : 'Journées'}</p><h1>Importez un historique pour commencer.</h1><p>{page === 'resultats' ? 'Les prévisions de votre fichier apparaîtront ici.' : 'Les regroupements de vos journées apparaîtront ici.'}</p><button className="btn primary" onClick={() => go('analyser')}>Importer un CSV <ArrowRight size={16}/></button></div>}</main>}
    {page === 'apropos' && <main className="content fade"><div className="page-intro"><h1>Les données du projet</h1><p>Les exemples réels proviennent d’UCI et d’Open Power System Data / CoSSMic. Ils couvrent un logement, des bâtiments professionnels et une école. Les simulations sont rangées séparément et signalées comme fictives. Vous pouvez aussi importer votre propre historique.</p></div><p>Les prévisions concernent l’énergie mesurée par le compteur choisi. Les regroupements comparent des journées complètes.</p><div className="example-sources"><a href="https://archive.ics.uci.edu/dataset/374/appliances-energy-prediction" target="_blank" rel="noreferrer">Source UCI <ArrowUpRight size={15}/></a><a href="https://data.open-power-system-data.org/household_data/2020-04-15/" target="_blank" rel="noreferrer">Source OPSD / CoSSMic <ArrowUpRight size={15}/></a></div></main>}
    <footer className="site-footer"><span>Smart Energy AI</span><button onClick={() => go('apropos')}>Origine des données</button></footer>
  </Suspense>;
}
const rootElement = document.getElementById('root');
if (rootElement) createRoot(rootElement).render(<React.StrictMode><App/></React.StrictMode>);
