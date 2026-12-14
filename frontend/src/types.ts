export type Page = 'accueil' | 'analyser' | 'resultats' | 'clustering' | 'apropos';
export type Scores = {rmse: number; mae: number; r2: number | null};
export type Prediction = {origin: string; target: string; actual: number; predicted: number; persistence: number; residual: number; interval_low?: number; interval_high?: number};
export type Evaluation = {folds: {origin: string; train_end: string; test_start: string; test_end: string; regression: Scores; baseline: Scores}[]; metrics: {regression: Scores; baseline: Scores}; unit: string; evaluated_points: number};
export type Capability = {id: string; label: string; enabled: boolean; preview_available?: boolean; reason: string; resolution: 'hour' | 'day'; method: string; unit: string; available_rows: number; required_rows: number; evaluation: Evaluation | null};
export type Analysis = {
  analysis_id: string; building: string; dataset: string; session_only: true; source: 'UCI' | 'import' | 'simulation' | 'real'; provenance?: ExampleFile | null;
  summary: {start: string; end: string; rows: number; complete_days: number; total_kwh: number; mean_wh: number};
  forecast: null | {model?: string; evaluation_subset?: 'test'; predictions: Prediction[]; metrics: Scores & {baseline_rmse: number}; periods: Record<string, {rows: number; origin_start: string; origin_end?: string; target_start?: string; target_end: string}>; threshold_wh: number; uncertainty?: {method: string; level: number; lower_residual_wh: number; upper_residual_wh: number; calibration_coverage: number; test_interval_coverage: number; note: string}};
  capabilities: Capability[]; warnings: string[]; alerts: (Prediction & {reason: string})[];
};
export type Future = {mode: 'future'; horizon: string; origin: string; unit: string; resolution: 'hour' | 'day'; method: string; predictions: {target: string; predicted: number}[]; history: {target: string; actual: number}[]; total_kwh: number; last_observed: number; evaluation: Evaluation; actual_available: false; quality?: 'evaluated' | 'exploratory'; quality_warning?: string | null};
export type Group = {cluster: number; days: number; mean_kwh_day: number; hourly_wh: number[]; peak_hour: number};
export type TreeLayout = {leaves: {node: number; x: number; height: number; days: number; cluster: number; dates: string[]}[]; branches: {node: number; left_x: number; right_x: number; left_height: number; right_height: number; height: number; days: number; cluster: number | null}[]; cut_height: number; cut_exact: boolean; max_height: number; truncated: boolean; total_days: number};
export type ClusterResult = {algorithm: 'kmeans' | 'hierarchy'; method: string | null; k: number; groups: Group[]; assignments: {date: string; cluster: number}[]; silhouette: number | null; sample: {total_days: number; used_days: number; reduced: boolean}; dendrogram: TreeLayout | null; comparisons: {method: string; dendrogram: TreeLayout}[];
  projection: {points: {x: number; y: number; cluster: number; date: string}[]; centers: {x: number; y: number; cluster: number}[]; explained_variance: number[]};
  correlation: {labels: string[]; matrix: (number | null)[][]}};
export type ExampleFile = {filename: string; building: string; duration: string; rows: number; start: string; end: string; source: 'simulation' | 'real'; bytes: number; provider?: string; source_url?: string; measurement_scope?: string; time_basis?: string};
