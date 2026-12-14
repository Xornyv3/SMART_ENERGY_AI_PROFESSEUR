"""Contrôles numériques indépendants sur les journées réellement mesurées par UCI."""
import numpy as np
import pandas as pd
import pytest
from scipy.cluster.hierarchy import cophenet, cut_tree, linkage
from scipy.spatial.distance import cdist, pdist, squareform
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from backend.clustering import run_clustering
from src.algorithms import kmeans
from src.data import ROOT
from backend.analysis import normalize
from backend.hourly_profiles import daily_profiles


@pytest.fixture(scope='module')
def observed():
    return normalize((ROOT / 'data/examples/horaires/reels/logement_uci_reel_horaire.csv').read_bytes(), {})


def verify_common(value, frame):
    profiles, _ = daily_profiles(frame)
    z = StandardScaler().fit_transform(profiles)
    labels = np.array([row['cluster'] for row in value['assignments']])
    assert value['stability_method'].startswith('ARI')
    assert all(candidate['stability'] is not None for candidate in value['selection'])
    np.testing.assert_allclose(value['standardized_profiles'], z)
    centers = np.array([z[labels == j].mean(axis=0) for j in range(value['k'])])
    np.testing.assert_allclose(value['centroids_standardized'], centers)
    distances = cdist(z, centers)
    np.testing.assert_allclose(value['distances_to_centroids'], distances)
    assert value['silhouette'] == pytest.approx(silhouette_score(z, labels))
    pca = PCA(n_components=2, svd_solver='full').fit(z)
    points = np.array([[row['x'], row['y']] for row in value['projection']['points']])
    np.testing.assert_allclose(points, pca.transform(z))
    np.testing.assert_allclose(value['projection']['explained_variance'], pca.explained_variance_ratio_)
    np.testing.assert_allclose([[p['x'], p['y']] for p in value['projection']['centers']], pca.transform(centers))
    periods = np.column_stack([profiles.iloc[:, h:h+6].sum(axis=1) for h in (0, 6, 12, 18)])
    np.testing.assert_allclose(value['correlation']['matrix'], np.corrcoef(periods.T))
    for group in value['groups']:
        members = profiles.iloc[labels == group['cluster']]
        assert len(members) == group['days']
        np.testing.assert_allclose(group['hourly_wh'], members.mean().to_numpy())
        assert group['mean_kwh_day'] == pytest.approx(members.sum(axis=1).mean()/1000)
    return z, labels, centers


def test_kmeans_all_assignments_and_inertia_on_real_uci(observed):
    result = run_clustering(observed, algorithm='kmeans', k=3, n_init=5)
    z, labels, centers = verify_common(result, observed)
    np.testing.assert_array_equal(labels, cdist(z, centers).argmin(axis=1))
    assert result['selection'][0]['inertia'] == pytest.approx(np.square(z - centers[labels]).sum())
    fit = kmeans(z, 3, n_init=5, seed=42)
    assert fit['converged']
    assert adjusted_rand_score(labels, fit['labels']) == 1


@pytest.mark.parametrize('method', ['single', 'complete', 'average', 'ward'])
def test_cah_fusions_cuts_and_cophenetic_on_real_uci(observed, method):
    result = run_clustering(observed, algorithm='hierarchy', k=3, n_init=5, method=method)
    z, labels, _ = verify_common(result, observed)
    tree = np.asarray(result['tree'])
    reference = linkage(z, method=method, metric='euclidean', optimal_ordering=True)
    np.testing.assert_allclose(tree, reference)
    members = {i: np.array([i]) for i in range(len(z))}
    for i, row in enumerate(tree):
        left, right = members[int(row[0])], members[int(row[1])]
        if method == 'ward':
            height = np.sqrt(2 * len(left) * len(right) / (len(left) + len(right))) * np.linalg.norm(z[left].mean(axis=0) - z[right].mean(axis=0))
        else:
            pairwise = cdist(z[left], z[right])
            height = {'single': np.min, 'complete': np.max, 'average': np.mean}[method](pairwise)
        assert row[2] == pytest.approx(height, abs=1e-9)
        assert int(row[3]) == len(left) + len(right)
        members[len(z) + i] = np.concatenate([left, right])
    assert adjusted_rand_score(labels, cut_tree(reference, n_clusters=3).ravel()) == 1
    assert result['cpcc'] == pytest.approx(cophenet(reference, pdist(z))[0])
    if result['dendrogram']['cut_exact']:
        cut = cut_tree(reference, height=result['dendrogram']['cut_height']).ravel()
        assert adjusted_rand_score(labels, cut) == 1
    for branch in result['dendrogram']['branches']:
        row = reference[branch['node'] - len(z)]
        assert branch['height'] == pytest.approx(row[2])
        assert branch['days'] == int(row[3])
    np.testing.assert_allclose(squareform(pdist(z)), squareform(pdist(np.asarray(result['standardized_profiles']))))


def test_kmeans_never_reports_an_unconverged_partition():
    x = np.array([[0.], [1.], [4.], [10.], [11.]])
    with pytest.raises(RuntimeError, match='convergée'):
        kmeans(x, 2, n_init=1, max_iter=1)
