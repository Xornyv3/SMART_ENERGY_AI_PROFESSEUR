import {useState} from 'react';
import {motion, useReducedMotion} from 'framer-motion';
import type {Analysis, ClusterResult, TreeLayout} from './types';
import {errorText, number, request} from './api';
import DataTable from './DataTable';
import './workspace.css';

const palette = ['#b17a4f', '#c7a33e', '#518e94', '#87669b', '#cc7e84', '#6380b3', '#76945d', '#aa7d9b'];
const names: Record<string, string> = {single: 'Single', complete: 'Complete', average: 'Average', ward: 'Ward'};

function PointCloud({data}: {data: ClusterResult}) {
  const [selected, setSelected] = useState('');
  const points = data.projection.points, centers = data.projection.centers;
  const all = [...points, ...centers], xs = all.map(p => p.x), ys = all.map(p => p.y);
  const xmin = Math.min(...xs), xmax = Math.max(...xs), ymin = Math.min(...ys), ymax = Math.max(...ys);
  const dx = Math.max(1, xmax-xmin), dy = Math.max(1, ymax-ymin);
  const lowX = xmin-dx*.12, highX = xmax+dx*.12, lowY = ymin-dy*.12, highY = ymax+dy*.12;
  const x = (v: number) => 80+(v-lowX)/(highX-lowX)*660;
  const y = (v: number) => 410-(v-lowY)/(highY-lowY)*340;
  const ticks = Array.from({length: 6}, (_, i) => i/5);
  return <><div className="scientific-figure"><svg viewBox="0 0 820 480" role="img" aria-label="Nuage de points des journées et centres des groupes">
    <rect width="820" height="480" rx="12" fill="#f7f4ed"/><rect x="80" y="70" width="660" height="340" fill="#fbf9f4" stroke="#bdb8b0"/>
    {ticks.map(f => <g key={f}><line x1={80+f*660} y1="70" x2={80+f*660} y2="410" stroke="#d9d4ca" strokeWidth=".8"/><line x1="80" y1={70+f*340} x2="740" y2={70+f*340} stroke="#d9d4ca" strokeWidth=".8"/><text x={80+f*660} y="430" textAnchor="middle" fill="#706a63" fontSize="12">{number(lowX+f*(highX-lowX), 1)}</text><text x="68" y={410-f*340+4} textAnchor="end" fill="#706a63" fontSize="12">{number(lowY+f*(highY-lowY), 1)}</text></g>)}
    {lowX <= 0 && highX >= 0 && <line x1={x(0)} x2={x(0)} y1="70" y2="410" stroke="#a9a298" strokeDasharray="4 4"/>}{lowY <= 0 && highY >= 0 && <line x1="80" x2="740" y1={y(0)} y2={y(0)} stroke="#a9a298" strokeDasharray="4 4"/>}
    {points.map(p => <circle key={p.date} cx={x(p.x)} cy={y(p.y)} r="4.6" fill={palette[p.cluster % palette.length]} fillOpacity=".68" tabIndex={0} role="button" aria-label={`Journée ${p.date}, groupe ${p.cluster+1}`} onClick={() => setSelected(`${p.date} : groupe ${p.cluster+1}`)} onKeyDown={e => {if (e.key === 'Enter') setSelected(`${p.date} : groupe ${p.cluster+1}`);}}><title>{p.date} — groupe {p.cluster+1}</title></circle>)}
    {centers.map(c => <g key={c.cluster} stroke={palette[c.cluster % palette.length]} strokeWidth="4" data-center={c.cluster}><path d={`M ${x(c.x)-11} ${y(c.y)} H ${x(c.x)+11} M ${x(c.x)} ${y(c.y)-11} V ${y(c.y)+11}`}/><circle cx={x(c.x)} cy={y(c.y)} r="15" fill="none" strokeWidth="1.2" strokeOpacity=".6"/><title>Centre du groupe {c.cluster+1}</title></g>)}
    <text x="410" y="461" textAnchor="middle" fill="#514a44" fontSize="13">Axe 1 ({number(data.projection.explained_variance[0]*100, 1)} % de variation)</text><text x="24" y="240" textAnchor="middle" transform="rotate(-90 24 240)" fill="#514a44" fontSize="13">Axe 2 ({number(data.projection.explained_variance[1]*100, 1)} % de variation)</text>
  </svg></div><p className="chart-caption">Chaque point est une journée. Les croix marquent les centres. Cette vue à deux axes résume les 24 heures utilisées pour le regroupement.</p>{selected && <p className="figure-selection" aria-live="polite">{selected}</p>}</>;
}

function Dendrogram({layout, method, count}: {layout: TreeLayout; method: string; count: number}) {
  const [selected, setSelected] = useState('');
  const width = 800, top = 35, bottom = 305;
  const x = (v: number) => 66+v*690/Math.max(1, layout.leaves.length-1);
  const y = (v: number) => bottom-v/(layout.max_height || 1)*(bottom-top);
  return <div className="dendrogram-sheet"><h3>{names[method]} <small>{count} groupes</small></h3><svg viewBox="0 0 800 365" role="img" aria-label={`Dendrogramme ${method}, coupe à ${count} groupes`}>
    <rect width="800" height="365" fill="#fbf9f4"/>
    {[0, .25, .5, .75, 1].map(f => <g key={f}><line x1="60" x2="775" y1={y(f*layout.max_height)} y2={y(f*layout.max_height)} stroke="#dfd9d0" strokeWidth=".7"/><text x="51" y={y(f*layout.max_height)+4} textAnchor="end" fill="#787166" fontSize="12">{number(f*layout.max_height, 1)}</text></g>)}
    <text x="15" y="170" transform="rotate(-90 15 170)" textAnchor="middle" fill="#62594e" fontSize="12">Distance de fusion</text>
    {layout.branches.map(b => <path key={b.node} d={`M ${x(b.left_x)} ${y(b.left_height)} V ${y(b.height)} H ${x(b.right_x)} V ${y(b.right_height)}`} fill="none" stroke={b.cluster === null ? '#514b46' : palette[b.cluster % palette.length]} strokeWidth="1.8" role="button" tabIndex={0} aria-label={`Fusion ${b.node}, ${b.days} journées`} onClick={() => setSelected(`Fusion de ${b.days} journées à la distance ${number(b.height, 3)}.`)} onKeyDown={e => {if (e.key === 'Enter') setSelected(`Fusion de ${b.days} journées à la distance ${number(b.height, 3)}.`);}}><title>{b.days} journées, hauteur {number(b.height, 3)}</title></path>)}
    <line x1="60" x2="775" y1={y(layout.cut_height)} y2={y(layout.cut_height)} stroke="#987148" strokeDasharray="6 4" strokeWidth="1.4" data-cut-height={layout.cut_height}/>
    {layout.leaves.map(leaf => <g key={leaf.node}><circle cx={x(leaf.x)} cy={y(leaf.height)} r="2.5" fill={palette[leaf.cluster % palette.length]}/><text x={x(leaf.x)} y="327" textAnchor="middle" fill="#6c6257" fontSize="10">{leaf.days === 1 ? '1' : leaf.days}</text><title>{leaf.dates.join(', ')}</title></g>)}
    <text x="410" y="351" textAnchor="middle" fill="#62594e" fontSize="12">Journées par feuille ou sous-groupe</text>
  </svg><p className="chart-caption">{layout.truncated ? `Arbre réduit à ${layout.leaves.length} feuilles, sur ${layout.total_days} journées.` : `${layout.total_days} journées.`} {!layout.cut_exact && 'Des fusions à la même hauteur rendent la coupe horizontale ambiguë.'}</p>{selected && <p className="figure-selection" aria-live="polite">{selected}</p>}</div>;
}

function Correlation({data}: {data: ClusterResult['correlation']}) {
  const cell = 82, left = 172, top = 88;
  const color = (v: number | null) => {
    if (v === null) return '#ddd8cf';
    const target = v >= 0 ? [174, 89, 57] : [62, 123, 151], base = [248, 245, 239];
    return `rgb(${base.map((b, i) => Math.round(b+(target[i]-b)*Math.abs(v))).join(',')})`;
  };
  return <div className="scientific-figure correlation-sheet"><svg viewBox="0 0 650 520" role="img" aria-label="Matrice de corrélation des consommations par période de la journée"><rect width="650" height="520" rx="12" fill="#f7f4ed"/>
    {data.matrix.map((row, i) => row.map((v, j) => <g key={`${i}-${j}`}><rect x={left+j*cell} y={top+i*cell} width={cell} height={cell} fill={color(v)} stroke="#f7f4ed" strokeWidth="2"/><text x={left+j*cell+cell/2} y={top+i*cell+cell/2+5} textAnchor="middle" fontSize="15" fill={v !== null && Math.abs(v) > .68 ? '#fff' : '#5d5147'}>{v === null ? '—' : number(v, 2)}</text><title>{data.labels[i]} et {data.labels[j]} : {v === null ? 'corrélation non définie' : number(v, 4)}</title></g>))}
    {data.labels.map((name, i) => <g key={name}><text x="158" y={top+i*cell+cell/2+4} textAnchor="end" fontSize="12" fill="#6b6057">{name}</text><text x={left+i*cell+cell/2} y="430" transform={`rotate(-25 ${left+i*cell+cell/2} 430)`} textAnchor="end" fontSize="12" fill="#6b6057">{name}</text></g>)}
    <defs><linearGradient id="energy-correlation" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stopColor={color(-1)}/><stop offset="50%" stopColor={color(0)}/><stop offset="100%" stopColor={color(1)}/></linearGradient></defs><rect x="540" y={top} width="18" height={cell*4} fill="url(#energy-correlation)"/>{[-1, 0, 1].map(v => <text key={v} x="565" y={top+(1-v)/2*cell*4+4} fill="#6b6057" fontSize="12">{v}</text>)}
  </svg></div>;
}

export default function Clustering({data}: {data: Analysis}) {
  const reducedMotion = useReducedMotion();
  const [algorithm, setAlgorithm] = useState<'kmeans' | 'hierarchy'>('kmeans'), [k, setK] = useState('auto'), [method, setMethod] = useState('ward');
  const [nInit, setNInit] = useState(20), [init, setInit] = useState('k-means++');
  const [result, setResult] = useState<ClusterResult | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [view, setView] = useState<'points' | 'trees' | 'correlation'>('points'), [allTrees, setAllTrees] = useState(true);
  const run = async () => {
    setBusy(true); setError('');
    try {
      const value = await request<ClusterResult>(`/api/analyses/${data.analysis_id}/clustering`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({algorithm, k: k === 'auto' ? 'auto' : Number(k), init, n_init: nInit, method})});
      setResult(value); setView(value.algorithm === 'hierarchy' ? 'trees' : 'points');
    } catch (err) {setError(errorText(err));} finally {setBusy(false);}
  };
  const maximumK = Math.min(20, data.summary.complete_days-1, 364);
  return <motion.div className="energy-workspace" initial={reducedMotion ? false : {opacity: 0, y: 8}} animate={{opacity: 1, y: 0}}><div className="workspace-heading"><div><p>Profils quotidiens</p><h1>Comparer les journées</h1><p>{data.building} — {data.summary.complete_days} journées complètes</p></div></div>
    <section className="panel cluster-controls"><p className="chart-caption">Chaque journée est représentée par ses 24 mesures horaires.</p><div className="studio-toolbar"><label>Regroupement<select value={algorithm} onChange={e => setAlgorithm(e.target.value as 'kmeans' | 'hierarchy')}><option value="kmeans">K-means</option><option value="hierarchy">CAH</option></select></label><label>Nombre de groupes<select value={k} onChange={e => setK(e.target.value)}><option value="auto">Automatique</option>{Array.from({length: Math.max(0, maximumK-1)}, (_, i) => <option key={i+2} value={i+2}>{i+2} groupes</option>)}</select></label>{algorithm === 'hierarchy' && <label>Liaison<select value={method} onChange={e => setMethod(e.target.value)}>{Object.entries(names).map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select></label>}<button className="btn primary" disabled={busy || data.summary.complete_days < 4 || nInit < 1 || nInit > 50} onClick={run}>{busy ? 'Calcul en cours…' : 'Afficher les groupes'}</button></div>
      {algorithm === 'kmeans' && <details className="compact-options"><summary>Réglages supplémentaires</summary><div className="studio-toolbar"><label>Initialisation<select value={init} onChange={e => setInit(e.target.value)}><option value="k-means++">K-means++</option><option value="random">Aléatoire</option></select></label><label>Nombre d’essais<input type="number" min="1" max="50" value={nInit} onChange={e => setNInit(Number(e.target.value))}/></label></div></details>}{error && <div className="feedback error" role="alert">{error}</div>}{data.summary.complete_days < 4 && <p>Au moins quatre journées complètes sont nécessaires.</p>}</section>
    {result ? <><section className="panel cluster-visuals"><div className="studio-toolbar visualization-tabs"><button aria-pressed={view === 'points'} onClick={() => setView('points')}>Nuage de points</button>{result.algorithm === 'hierarchy' && <button aria-pressed={view === 'trees'} onClick={() => setView('trees')}>Dendrogrammes</button>}<button aria-pressed={view === 'correlation'} onClick={() => setView('correlation')}>Corrélations</button></div>
      <div className="chart-heading"><div><h2>{view === 'points' ? `${result.k} groupes de journées` : view === 'trees' ? 'Les rapprochements entre journées' : 'Les consommations selon le moment de la journée'}</h2><p>{result.sample.reduced ? `${result.sample.used_days} journées représentées parmi ${result.sample.total_days}.` : `${result.sample.used_days} journées représentées.`}</p></div></div>
      {view === 'points' && <PointCloud data={result}/>}{view === 'correlation' && <><Correlation data={result.correlation}/><p className="chart-caption">Les couleurs montrent si les consommations de deux périodes évoluent ensemble d’une journée à l’autre. Une case vide indique un calcul non défini.</p></>}
      {view === 'trees' && <><label className="tree-comparison-option"><input type="checkbox" checked={allTrees} onChange={e => setAllTrees(e.target.checked)}/>Comparer les quatre liaisons</label><div className={allTrees ? 'dendrogram-grid' : 'dendrogram-single'}>{(allTrees ? result.comparisons : result.comparisons.filter(c => c.method === result.method)).map(item => <Dendrogram key={`${item.method}-${result.k}`} layout={item.dendrogram} method={item.method} count={result.k}/>)}</div><p className="chart-caption">Le trait pointillé indique la coupe pour {result.k} groupes. Cliquez sur une branche pour consulter sa hauteur de fusion.</p></>}
      <div className="group-key">{result.groups.map(g => <div key={g.cluster}><span style={{background: palette[g.cluster % palette.length]}}/><b>Groupe {g.cluster+1}</b><p>{g.days} journées<br/>{number(g.mean_kwh_day)} kWh/jour en moyenne</p></div>)}</div>
    </section><details className="panel advanced-section"><summary>Consulter ou exporter les affectations</summary><div className="export-actions"><a href={`/api/analyses/${data.analysis_id}/export?kind=clustering`}>Résultats du regroupement JSON</a><a href={`/api/analyses/${data.analysis_id}/export?kind=distances`}>Distances CSV</a></div><DataTable rows={result.assignments.map(row => ({date: row.date, group: row.cluster+1}))} columns={[{key: 'date', label: 'Journée'}, {key: 'group', label: 'Groupe'}]}/></details></> : <div className="panel chart-placeholder">Choisissez une méthode, puis affichez les groupes.</div>}
  </motion.div>;
}
