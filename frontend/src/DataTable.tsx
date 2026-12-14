import {useState} from 'react';
import {number} from './api';

type Cell = string | number | boolean | null | undefined;
export default function DataTable({rows, columns, pageSize = 12}: {rows: Record<string, Cell>[]; columns: {key: string; label: string}[]; pageSize?: number}) {
  const [page, setPage] = useState(0);
  const pages = Math.max(1, Math.ceil(rows.length / pageSize));
  const current = Math.min(page, pages-1);
  return <div className="advanced-table"><div className="table-wrap"><table><thead><tr>{columns.map(c => <th key={c.key} scope="col">{c.label}</th>)}</tr></thead><tbody>
    {rows.slice(current*pageSize, (current+1)*pageSize).map((row, i) => <tr key={current*pageSize+i}>{columns.map(c => <td key={c.key}>{typeof row[c.key] === 'number' ? number(row[c.key], 5) : String(row[c.key] ?? '—')}</td>)}</tr>)}
  </tbody></table></div><div className="table-pagination"><span>{rows.length} lignes · page {current+1}/{pages}</span><div><button disabled={current === 0} onClick={() => setPage(current-1)}>Précédent</button><button disabled={current === pages-1} onClick={() => setPage(current+1)}>Suivant</button></div></div></div>;
}
