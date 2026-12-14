"""Implémentations pédagogiques NumPy ; aucun appel sklearn dans ces algorithmes."""
import numpy as np


def cost_gradient(design, y, theta):
    # Colonne de 1 incluse : theta[0] est le biais b ; les autres sont les a_j.
    error = design @ theta - y
    cost = float(error @ error / (2 * len(y)))
    gradient = design.T @ error / len(y)
    return cost, gradient


def gradient_descent(x, y, max_iter=100000, tolerance=1e-9):
    design = np.column_stack([np.ones(len(x)), x])
    # H et q évitent de parcourir toutes les observations à chaque itération.
    hessian = design.T @ design / len(y)
    q = design.T @ y / len(y)
    constant = float(y @ y / (2 * len(y)))
    eta = 0.95 / np.linalg.eigvalsh(hessian).max()
    theta = np.zeros(design.shape[1])
    history = []
    converged = False
    for step in range(max_iter + 1):
        gradient = hessian @ theta - q
        cost = float(0.5 * theta @ hessian @ theta - q @ theta + constant)
        if step % 20 == 0 or np.linalg.norm(gradient) < tolerance or step == max_iter:
            history.append((step, cost, float(np.linalg.norm(gradient))))
        if np.linalg.norm(gradient) < tolerance:
            converged = True
            break
        if step < max_iter:
            theta -= eta * gradient  # Descendre dans le sens opposé au gradient.
    return theta, np.array(history), {'eta': float(eta), 'iterations': step, 'converged': converged,
                                     'gradient_norm': float(np.linalg.norm(gradient))}


def kmeans_plus_plus(x, k, rng):
    centers = [x[rng.integers(len(x))].copy()]
    while len(centers) < k:
        # D² : un point éloigné des centres actuels a plus de chances d'être choisi.
        d2 = ((x[:, None, :] - np.array(centers)[None, :, :]) ** 2).sum(axis=2).min(axis=1)
        if d2.sum() == 0:
            raise ValueError('K dépasse le nombre de points distincts.')
        centers.append(x[rng.choice(len(x), p=d2 / d2.sum())].copy())
    return np.array(centers)


def kmeans(x, k, n_init=20, seed=42, max_iter=500, init='k-means++'):
    if not 1 < k < len(x) or n_init < 1 or init not in ('k-means++', 'random'):
        raise ValueError('K ou n_init invalide.')
    rng = np.random.default_rng(seed)
    best = None
    for restart in range(n_init):
        centers = kmeans_plus_plus(x, k, rng) if init == 'k-means++' else x[rng.choice(len(x), k, replace=False)].copy()
        previous = None
        converged = False
        for iteration in range(max_iter):
            distances = ((x[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
            labels = distances.argmin(axis=1)
            if previous is not None and np.array_equal(labels, previous):
                converged = True
                break
            new_centers = []
            used = set()
            for j in range(k):
                if np.any(labels == j):
                    new_centers.append(x[labels == j].mean(axis=0))
                else:
                    farthest = next(int(i) for i in np.argsort(distances.min(axis=1))[::-1] if int(i) not in used)
                    used.add(farthest)
                    new_centers.append(x[farthest].copy())
            centers = np.array(new_centers)
            previous = labels.copy()
        if not converged:
            continue
        labels = ((x[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2).argmin(axis=1)
        inertia = float(((x - centers[labels]) ** 2).sum())
        if len(np.unique(labels)) != k:
            continue
        if best is None or inertia < best['inertia']:
            best = {'centers': centers.copy(), 'labels': labels.copy(), 'inertia': inertia,
                    'iterations': iteration + 1, 'converged': converged, 'restart': restart}
    if best is None:
        raise RuntimeError('Aucune partition convergée : vérifier les points distincts ou augmenter max_iter.')
    return best
