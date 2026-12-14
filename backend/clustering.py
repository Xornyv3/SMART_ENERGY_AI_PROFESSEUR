"""Clustering descriptif réglable, indépendant des régressions enregistrées."""
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import linkage, cut_tree, cophenet
from scipy.spatial.distance import pdist, squareform, cdist
from sklearn.metrics import silhouette_score, adjusted_rand_score
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from src.algorithms import kmeans
from backend.hourly_profiles import daily_profiles


def silhouette(z, labels):
    return float(silhouette_score(z, labels)) if 1 < len(np.unique(labels)) < len(z) else None


def groups(profiles, labels):
    result = []
    for j in sorted(np.unique(labels)):
        center = profiles.iloc[labels == j].mean().to_numpy()
        result.append({'cluster': int(j), 'days': int((labels == j).sum()),
                       'mean_kwh_day': float(center.sum()/1000), 'hourly_wh': center.tolist(),
                       'peak_hour': int(center.argmax())})
    return result


def stability_ari(z, k, n_init=20, seeds=(42, 43, 44, 45, 46)):
    fitted = []
    for seed in seeds:
        try:
            result = kmeans(z, k, n_init=n_init, seed=seed, init='k-means++')
            fitted.append(result['labels'])
        except (ValueError, RuntimeError):
            continue
    if len(fitted) < 2:
        return None
    scores = [adjusted_rand_score(fitted[i], fitted[j])
              for i in range(len(fitted)) for j in range(i + 1, len(fitted))]
    return {'mean_ari': float(np.mean(scores)), 'min_ari': float(np.min(scores)),
            'runs': len(fitted)}


def ordered_labels(profiles, labels):
    order = sorted(np.unique(labels), key=lambda j: profiles.iloc[labels == j].sum(axis=1).mean())
    return np.array([order.index(j) for j in labels])


def dendrogram_layout(tree, labels, dates, k, max_leaves=40):
    n = len(dates)
    memberships = {i: [i] for i in range(n)}
    for i, row in enumerate(tree):
        memberships[n+i] = memberships[int(row[0])] + memberships[int(row[1])]
    # Les sous-arbres contractés ne traversent pas la coupe de la partition choisie.
    roots = [2*n-2]
    while True:
        candidates = [node for node in roots if node >= n and
                      (len(roots) < max(max_leaves, k) or len(set(labels[memberships[node]])) > 1)]
        if not candidates:
            break
        node = max(candidates, key=lambda v: (tree[v-n][2], v))
        at = roots.index(node)
        roots[at:at+1] = [int(tree[node-n][0]), int(tree[node-n][1])]
    root_set, positions, nodes, branches = set(roots), {}, [], []
    def height(node):
        # Une feuille contractée se place sur la base, comme dans un arbre tronqué usuel.
        return float(tree[node-n][2]) if node >= n and node not in root_set else 0.0
    for i, node in enumerate(roots):
        positions[node] = float(i)
        members = memberships[node]
        nodes.append({'node': node, 'x': float(i), 'height': height(node), 'days': len(members),
                      'collapsed_height': float(tree[node-n][2]) if node >= n else 0.0,
                      'cluster': int(labels[members[0]]), 'dates': [dates[j] for j in members]})
    def visit(node):
        if node in root_set:
            return positions[node]
        a, b = (int(v) for v in tree[node-n][:2])
        xa, xb = visit(a), visit(b)
        members = memberships[node]
        cluster = int(labels[members[0]]) if len(set(labels[members])) == 1 else None
        branches.append({'node': node, 'left_x': xa, 'right_x': xb, 'left_height': height(a),
                         'right_height': height(b), 'height': height(node), 'days': len(members), 'cluster': cluster})
        return (xa+xb)/2
    visit(2*n-2)
    # Une coupe exacte à K peut être impossible si plusieurs fusions ont la même hauteur.
    lower = float(tree[n-k-1][2]) if k < n else 0.0
    upper = float(tree[n-k][2])
    return {'leaves': nodes, 'branches': branches, 'cut_height': (lower+upper)/2,
            'cut_exact': bool(upper > lower), 'cut_bounds': [lower, upper],
            'max_height': float(tree[-1][2]), 'truncated': len(roots) < n, 'total_days': n}


def run_clustering(df, algorithm='kmeans', k='auto', init='k-means++', n_init=20, method='ward'):
    profiles, incomplete = daily_profiles(df)
    total = len(profiles)
    if total < 4:
        raise ValueError('Au moins quatre journées calendaires complètes sont nécessaires au clustering.')
    # Réduction déterministe explicitée, commune à la standardisation et aux partitions.
    if total > 365:
        profiles = profiles.iloc[np.linspace(0, total-1, 365, dtype=int)]
    if algorithm not in ('kmeans', 'hierarchy') or method not in ('single', 'complete', 'average', 'ward'):
        raise ValueError('Algorithme ou liaison CAH inconnu.')
    if init not in ('k-means++', 'random') or not 1 <= n_init <= 50:
        raise ValueError('Initialisation incorrecte ou n_init hors de 1 à 50.')
    if k != 'auto' and (not isinstance(k, int) or not 2 <= k <= min(20, len(profiles)-1)):
        raise ValueError('K doit être entre 2 et min(20, nombre de journées moins 1).')
    scaler = StandardScaler()
    z = scaler.fit_transform(profiles)
    candidates, fits = [], {}
    for count in (range(2, min(8, len(z)-1)+1) if k == 'auto' else [k]):
        try:
            fitted = kmeans(z, count, n_init=n_init, seed=42, init=init)
        except (ValueError, RuntimeError):
            if k != 'auto':
                raise
            continue
        fits[count] = fitted
        candidates.append({'k': count, 'inertia': fitted['inertia'], 'silhouette': silhouette(z, fitted['labels']),
                           'stability': stability_ari(z, count, n_init=n_init)})
    if not candidates:
        raise ValueError('Les journées ne présentent pas assez de profils distincts pour former plusieurs groupes.')
    count = max(candidates, key=lambda row: (row['silhouette'] if row['silhouette'] is not None else -2, -row['k']))['k']
    km_labels = ordered_labels(profiles, fits[count]['labels'])
    labels, tree, cpcc, layout = km_labels, None, None, None
    comparisons = []
    distances = pdist(z)
    dates = [str(d.date()) for d in profiles.index]
    if algorithm == 'hierarchy':
        for criterion in ('ward', 'average', 'complete', 'single'):
            candidate_tree = linkage(z, method=criterion, metric='euclidean', optimal_ordering=True)
            candidate_labels = ordered_labels(profiles, cut_tree(candidate_tree, n_clusters=count).ravel())
            candidate_cpcc = float(cophenet(candidate_tree, distances)[0]) if np.std(distances) else None
            candidate_layout = dendrogram_layout(candidate_tree, candidate_labels, dates, count, max_leaves=30)
            comparisons.append({'method': criterion, 'dendrogram': candidate_layout,
                                'cpcc': candidate_cpcc, 'silhouette': silhouette(z, candidate_labels)})
            if criterion == method:
                tree, labels, cpcc, layout = candidate_tree, candidate_labels, candidate_cpcc, candidate_layout
    result_groups = groups(profiles, labels)
    centroids_z = np.array([z[labels == j].mean(axis=0) for j in range(count)])
    pca = PCA(n_components=2, svd_solver='full').fit(z)
    coordinates = pca.transform(z)
    centers_2d = pca.transform(centroids_z)
    periods = np.column_stack([profiles.iloc[:, start:start+6].sum(axis=1) for start in (0, 6, 12, 18)])
    correlation = pd.DataFrame(periods).corr().to_numpy()
    return {'algorithm': algorithm, 'method': method if algorithm == 'hierarchy' else None,
            'k': count, 'init': init, 'n_init': n_init, 'seed': 42, 'silhouette': silhouette(z, labels),
            'cpcc': cpcc, 'ari_vs_kmeans': float(adjusted_rand_score(km_labels, labels)),
            'selection': candidates, 'stability_method': 'ARI entre plusieurs réinitialisations K-means',
            'groups': result_groups,
            'assignments': [{'date': date, 'cluster': int(label)} for date, label in zip(dates, labels)],
            'centroids_standardized': centroids_z.tolist(), 'distances_to_centroids': cdist(z, centroids_z).tolist(),
            'distances': squareform(distances).tolist() if len(z) <= 60 else None,
            'distance_export_required': len(z) > 60, 'standardized_profiles': z.tolist(),
            'tree': tree.tolist() if tree is not None else None, 'dendrogram': layout, 'comparisons': comparisons,
            'projection': {'points': [{'x': float(v[0]), 'y': float(v[1]), 'cluster': int(c), 'date': date}
                                       for v, c, date in zip(coordinates, labels, dates)],
                           'centers': [{'x': float(v[0]), 'y': float(v[1]), 'cluster': j} for j, v in enumerate(centers_2d)],
                           'explained_variance': pca.explained_variance_ratio_.tolist()},
            'correlation': {'labels': ['Nuit (0–6 h)', 'Matin (6–12 h)', 'Après-midi (12–18 h)', 'Soir (18–24 h)'],
                            'matrix': [[float(v) if np.isfinite(v) else None for v in row] for row in correlation]},
            'sample': {'total_days': total, 'used_days': len(z), 'reduced': total > len(z),
                       'excluded_partial_days': len(incomplete)}, 'unit': 'Wh / heure'}
