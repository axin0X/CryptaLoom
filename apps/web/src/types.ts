/** API contract mirrors `cryptaloom.api.schemas` and the domain models. */

export type ScanStatus = 'queued' | 'running' | 'completed' | 'partial' | 'failed' | 'cancelled';

export interface ScanConfig {
  excluded_dirs: string[];
  enabled_languages: string[];
  analyzers: Record<string, boolean>;
  max_file_size_bytes: number;
  max_depth: number;
  follow_symlinks: boolean;
  respect_gitignore: boolean;
}

export interface PlatformInfo {
  system: string;
  release: string;
  machine: string;
  python_version: string;
}

export interface Project {
  project_id: string;
  name: string;
  root_path: string;
  created_at: string;
  updated_at: string;
  scan_config: ScanConfig;
  platform_info: PlatformInfo | null;
  is_fixture: boolean;
}

export interface ScanScope {
  scanned_paths: string[];
  excluded_paths: string[];
  languages: string[];
  file_count: number;
  total_bytes: number | null;
  truncated: boolean;
}

/** Benchmark coverage snapshot (`GET /api/benchmark`, report `coverage.benchmark`). */
export interface BenchmarkMetric {
  numerator: number;
  denominator: number;
  value: number | null;
}

export interface BenchmarkSplitStatus {
  samples: number;
  annotated_sites: number;
  crypto_sites: number;
  parse_coverage: BenchmarkMetric;
  confirmed_recall: BenchmarkMetric;
  candidate_inclusive_recall: BenchmarkMetric;
  confirmed_precision: BenchmarkMetric;
  semantic_accuracy: BenchmarkMetric;
  library_attribution_accuracy: BenchmarkMetric;
}

export interface BenchmarkStatus {
  schema: string;
  generated_from: string;
  engine_version: string;
  review: string;
  corpus: { kind: string; license: string };
  languages: string[];
  splits: Record<string, BenchmarkSplitStatus>;
  note: string;
}

/** CBOM export envelope from GET /api/scans/{id}/cbom.
 * The BOM itself is a CycloneDX 1.7 document; the UI only reads the summary,
 * warnings and schema provenance — never invents statistics. */
export interface CbomWarning {
  code: string;
  message: string;
  count: number;
}

export interface CbomSummary {
  spec_version: string;
  exporter_version: string;
  components_total: number;
  cryptographic_assets: number;
  library_components: number;
  dependencies: number;
  completeness: string;
  warnings_total: number;
  warning_codes: string[];
  reserved_asset_types_not_emitted: string[];
}

export interface CbomSchemaProvenance {
  spec_version: string;
  schema_tag: string;
  source: string;
  sha256: Record<string, string>;
}

export interface CbomEnvelope {
  bom: Record<string, unknown>;
  warnings: CbomWarning[];
  summary: CbomSummary;
  schema: CbomSchemaProvenance;
}

export interface ScanRun {
  scan_id: string;
  project_id: string;
  status: ScanStatus;
  started_at: string;
  finished_at: string | null;
  scanner_version: string;
  summary: Record<string, number>;
  errors: string[];
  warnings: string[];
  scope: ScanScope | null;
}

export interface ScanPageItem extends ScanRun {
  readonly deletable: boolean;
  readonly delete_block_reason: string | null;
}

export interface ScanPage {
  total: number;
  matched: number;
  items: ScanPageItem[];
  limit: number;
  offset: number;
}

export interface ScanEntry {
  path: string;
  entry_type: string;
  language: string | null;
  size_bytes: number | null;
  reason: string | null;
}

export interface ScanEntries {
  scan_id: string;
  total: number;
  matched: number;
  counts: Record<string, number>;
  items: ScanEntry[];
  limit: number;
  offset: number;
}

export interface ExtractedParameter {
  name: string;
  value: string | number | boolean | null;
  kind: string;
  unknown_reason: string | null;
  sensitive: boolean;
}

export interface Finding {
  finding_id: string;
  rule_id: string;
  rule_pack_id: string;
  rule_version: number;
  symbol: string;
  scope?: string | null;
  algorithm: string;
  usage: string;
  operation: string;
  parameters: ExtractedParameter[];
  semantic_basis: string[];
  unknown_fields: string[];
  confidence_level: string;
  finding_status: string;
  review_status: string;
  evidence_types: string[];
  location: { path: string; line_start: number; line_end: number | null };
  limitations: string[];
  degraded: boolean;
  excerpt_digest: string;
  excerpt_length: number;
}

export interface ScanFindings {
  scan_id: string;
  total: number;
  matched: number;
  counts: Record<string, Record<string, number>>;
  items: Finding[];
  limitation: string;
}

export interface Health {
  status: string;
  service?: string;
  version: string;
  py_version: string;
  platform: string;
  data_dir: string;
  db_path: string;
  schema_version: number;
}

export interface RestoreResponse {
  ok: boolean;
  detail: string;
  pre_restore_path: string;
  schema_version: number;
  recovered_scans: string[];
}

export interface DesktopRuntimeInfo {
  appVersion: string;
  backendOwned: boolean;
  port: number;
}

export interface RuleCatalogItem {
  rule_id: string;
  rule_pack_id: string;
  rule_version: number;
  rule_type: string;
  language: string;
  library: string | null;
  symbols: string[];
  match_kind: string;
  algorithm: string;
  usage: string;
  operation_type: string;
  api_role: string;
  confidence_requirement: string;
  limitations: string[];
  enabled: boolean;
}

export interface RulePackSummary {
  rule_pack_id: string;
  rule_pack_version: number;
  description: string;
  rule_count: number;
  languages: string[];
}

export interface RuleCatalog {
  stats: Record<string, number>;
  packs: RulePackSummary[];
  items: RuleCatalogItem[];
}

export interface RuleValidation {
  ok: boolean;
  checked_at: string;
  stats: Record<string, number>;
  unresolved: {
    algorithms: string[];
    libraries: string[];
  };
  packs: Array<{
    rule_pack_id: string;
    rule_pack_version: number;
    rule_count: number;
  }>;
  limitation: string;
}

/** Rule-hit counters written by a scan that had detection wired. */
export interface AssetsMeasured {
  total: number;
  confirmed: number;
  candidate: number;
  degraded: number;
}

/**
 * ``available: false`` means the running service had no rule registry, so there
 * is nothing to measure. ``available: true`` means these are real counts - but
 * still rule *hits*, not de-duplicated assets, which is why ``note`` and
 * ``limitation`` travel with the numbers instead of living in the UI copy.
 */
export type Assets =
  | { available: false; reason: string }
  | { available: true; measured: AssetsMeasured; note: string; limitation: string };

export interface Summary {
  projects: { total: number };
  scans: {
    scans_total: number;
    scans_finished: number;
    scans_active: number;
    recent: ScanRun[];
  };
  coverage: {
    files_scanned: number;
    bytes_scanned: number;
    languages: Record<string, number>;
    note: string;
  };
  assets: Assets;
  asset_inventory?: AssetSummary;
  data_dir: string;
  generated_at: string;
}

export interface SettingsValues {
  values: { default_scan_config: ScanConfig };
}

export interface ActionResponse {
  ok: boolean;
  detail: string;
}

export interface AssetSummary {
  project_id?: string | null;
  total: number;
  current_total: number;
  historical_total: number;
  stale_total: number;
  needs_review: number;
  unreviewed: number;
  by_algorithm: Record<string, number>;
  by_usage: Record<string, number>;
  by_operation: Record<string, number>;
  by_library: Record<string, number>;
  by_confidence: Record<string, number>;
  by_finding_status: Record<string, number>;
  by_review_status: Record<string, number>;
}

export interface CryptoAsset {
  asset_id: string;
  project_id?: string | null;
  algorithm_id: string;
  usage_type: string;
  operation: string;
  parameters: Record<string, string | number | boolean>;
  component_id?: string | null;
  library_id?: string | null;
  protocol_id?: string | null;
  source_locations: Array<{ path: string; line_start: number; line_end?: number | null }>;
  confidence_level: string;
  finding_status: string;
  review_status: string;
  first_seen_scan_id?: string | null;
  last_seen_scan_id?: string | null;
  finding_count: number;
  unknown_fields: string[];
  limitations: string[];
  is_current: boolean;
  pqc_assessment?: PQCAssessment;
  guomi_assessment?: GuomiAssessment;
}

export interface PQCContext {
  data_confidentiality_years: number | null;
  migration_duration_years: number | null;
  deployment_protocol: string | null;
  performance_constraints: string[];
  max_signature_bytes: number | null;
  max_public_key_bytes: number | null;
  max_ciphertext_bytes: number | null;
}

export interface PQCReference {
  identifier: string;
  title: string;
  version: string | null;
  url: string | null;
}

export interface PQCCandidate {
  algorithm_id: string;
  parameter_sets: string[];
  rationale: string;
  preconditions: string[];
  impact_scope: string[];
  tradeoffs: string[];
  constraint_checks: string[];
  requires_manual_decision: boolean;
  references: PQCReference[];
}

export interface PQCRiskFactor {
  factor_id: string;
  description: string;
}

export interface PQCAssessment {
  assessment_id: string;
  asset_id: string;
  profile: 'pqc';
  status: 'evaluated';
  rule_pack_id: string;
  rule_pack_version: string;
  context: PQCContext;
  context_digest: string;
  context_scope?: 'default' | 'provided';
  exposure:
    'quantum_vulnerable' | 'not_primary_pqc_target' | 'already_standardized_pqc' | 'unknown';
  verdict:
    'migration_recommended' | 'context_review' | 'needs_review' | 'no_unconditional_replacement';
  migration_status: 'not_started';
  current_compromise_asserted: false;
  rationale: string[];
  risk_factors: PQCRiskFactor[];
  candidates: PQCCandidate[];
  impacted_components: string[];
  unknowns: string[];
  manual_review: string[];
  limitations: string[];
  rule: {
    rule_id: string;
    rule_version: number;
    rationale: string;
    references: PQCReference[];
  };
}

export interface PQCProjectAssessment {
  project_id: string;
  profile: 'pqc';
  status: 'evaluated';
  migration_status: 'not_started';
  rule_pack_id: string;
  rule_pack_version: string;
  context: PQCContext;
  context_digest: string;
  context_scope?: 'default' | 'provided';
  /** Fingerprint of the asset snapshot; changes when a scan moves the inventory. */
  snapshot_digest?: string | null;
  total: number;
  items: PQCAssessment[];
  returned?: number;
  limit?: number;
  offset?: number;
  verdict_counts?: Record<string, number>;
  exposure_counts?: Record<string, number>;
  limitation: string;
}

export interface PQCContextInput {
  data_confidentiality_years?: number | null;
  migration_duration_years?: number | null;
  deployment_protocol?: string | null;
  performance_constraints?: string[];
  max_signature_bytes?: number | null;
  max_public_key_bytes?: number | null;
  max_ciphertext_bytes?: number | null;
}

export type GuomiImpactScope =
  'interface' | 'certificate' | 'protocol' | 'key_management' | 'data_format';

export type GuomiCandidateRole =
  | 'signature'
  | 'key_exchange'
  | 'key_encapsulation'
  | 'public_key_encryption'
  | 'certificate'
  | 'hash'
  | 'mac'
  | 'symmetric'
  | 'stream'
  | 'protocol'
  | 'unknown';

export interface GuomiContext {
  deployment_protocol: string | null;
  target_runtime: 'gmssl' | 'tongsuo' | 'openssl' | 'other' | 'unknown' | null;
  key_management_constraints: string[];
  data_format_constraints: string[];
}

export interface GuomiImpact {
  scope: GuomiImpactScope;
  description: string;
}

export interface GuomiCandidate {
  algorithm_id: string;
  name: string;
  role: GuomiCandidateRole;
  parameter_sets: string[];
  rationale: string;
  preconditions: string[];
  impacts: GuomiImpact[];
  tradeoffs: string[];
  constraint_checks: string[];
  requires_manual_decision: true;
  references: PQCReference[];
}

export interface GuomiAssessment {
  assessment_id: string;
  asset_id: string;
  profile: 'guomi';
  status: 'evaluated';
  rule_pack_id: string;
  rule_pack_version: string;
  context: GuomiContext;
  context_digest: string;
  context_scope?: 'default' | 'provided';
  exposure: 'traditional_algorithm' | 'guomi_algorithm' | 'not_guomi_target' | 'unknown';
  verdict: 'guomi_candidate' | 'already_guomi' | 'needs_review' | 'not_applicable';
  compliance_claimed: false;
  sm2_role: GuomiCandidateRole | null;
  rationale: string[];
  candidates: GuomiCandidate[];
  impacted_components: string[];
  unknowns: string[];
  manual_review: string[];
  limitations: string[];
  rule: {
    rule_id: string;
    rule_version: number;
    rationale: string;
    references: PQCReference[];
  };
}

export interface GuomiProjectAssessment {
  project_id: string;
  profile: 'guomi';
  status: 'evaluated';
  compliance_claimed: false;
  rule_pack_id: string;
  rule_pack_version: string;
  context: GuomiContext;
  context_digest: string;
  context_scope?: 'default' | 'provided';
  /** Fingerprint of the asset snapshot; changes when a scan moves the inventory. */
  snapshot_digest?: string | null;
  total: number;
  items: GuomiAssessment[];
  returned?: number;
  limit?: number;
  offset?: number;
  verdict_counts?: Record<string, number>;
  exposure_counts?: Record<string, number>;
  limitation: string;
}

export interface GuomiContextInput {
  deployment_protocol?: string | null;
  target_runtime?: 'gmssl' | 'tongsuo' | 'openssl' | 'other' | 'unknown' | null;
  key_management_constraints?: string[];
  data_format_constraints?: string[];
}

export type GuomiStandardKind = 'national' | 'industry';
export type GuomiStandardRole =
  'requirements' | 'testing' | 'process' | 'protocol' | 'algorithm' | 'certificate';
export type GuomiStandardStatus = 'current' | 'superseded' | 'draft' | 'withdrawn';

export interface GuomiStandardEntry {
  standard_id: string;
  title: string;
  kind: GuomiStandardKind;
  role: GuomiStandardRole;
  status: GuomiStandardStatus;
  published_at: string | null;
  effective_at: string | null;
  replaces: string[];
  scope: string;
  source_url: string;
  verified_at: string;
  notes: string[];
}

export interface GuomiStandardCatalog {
  catalog_id: string;
  catalog_version: string;
  verification_date: string;
  description: string;
  standards: GuomiStandardEntry[];
}

export type GuomiEvidenceStatus =
  'evidence_observed' | 'no_evidence_in_scope' | 'manual_review' | 'not_assessable';
export type GuomiEvidenceCoverage = 'full' | 'partial' | 'none';
export type GuomiEvidenceKind = 'asset' | 'certificate' | 'tlcp_config';
export type GuomiEvidenceRole = 'direct' | 'supporting' | 'ambiguous' | 'traditional';
export type GuomiControlLayer = 'application_data' | 'network_communication' | 'device_compute';

export interface GuomiEvidenceReference {
  kind: GuomiEvidenceKind;
  ref_id: string;
  summary: string;
  evidence_role: GuomiEvidenceRole;
  confidence: string | null;
}

export interface GuomiControlEvidence {
  control_id: string;
  title: string;
  layer: GuomiControlLayer;
  requirement: string;
  standard_id: string;
  clause: string;
  level: 3 | 4;
  strength: '应' | '宜' | '可';
  status: GuomiEvidenceStatus;
  coverage: GuomiEvidenceCoverage;
  evidence: GuomiEvidenceReference[];
  scope: string[];
  limitations: string[];
  manual_review: string[];
  rationale: string;
  not_assessable_reason: string | null;
}

export interface GuomiEvidenceScope {
  source_asset_count: number;
  certificate_status: 'not_requested' | 'completed' | 'partial';
  certificate_count: number;
  tlcp_status: 'not_requested' | 'completed' | 'partial';
  tlcp_config_count: number;
  tlcp_error_count: number;
  tools_probed: boolean;
  tool_available: string[];
  note: string;
}

export interface GuomiEvidenceReport {
  report_id: string;
  project_id: string;
  profile: 'guomi_evidence';
  status: 'evaluated';
  compliance_claimed: false;
  catalog_id: string;
  catalog_version: string;
  mapping_id: string;
  mapping_version: string;
  requirements_standard_id: string;
  assessment_standard_ids: string[];
  process_standard_ids: string[];
  context: {
    system_level: 3 | 4;
    source_assets: 'project_assets';
    certificate_input: boolean;
    tlcp_input: boolean;
    tools_probed: boolean;
  };
  context_digest: string;
  input_digest: string;
  scope: GuomiEvidenceScope;
  total_controls: number;
  status_counts: Record<string, number>;
  items: GuomiControlEvidence[];
  limitation: string;
}

export interface AssetList {
  project_id?: string | null;
  total: number;
  matched: number;
  items: CryptoAsset[];
  limit: number;
  offset: number;
  summary: AssetSummary;
  limitation: string;
}

export interface AssetDetail {
  asset: CryptoAsset;
  findings: Finding[];
  assessments: {
    pqc: PQCAssessment;
    guomi: GuomiAssessment;
  };
  limitation: string;
}

export interface AssetQuery {
  project_id?: string | undefined;
  q?: string | undefined;
  algorithm?: string | undefined;
  usage?: string | undefined;
  operation?: string | undefined;
  library?: string | undefined;
  confidence?: string | undefined;
  finding_status?: string | undefined;
  review_status?: string | undefined;
  sort?: string | undefined;
  order?: 'asc' | 'desc' | undefined;
  limit?: number | undefined;
  offset?: number | undefined;
  include_stale?: boolean | undefined;
}

export interface GraphNode {
  node_id: string;
  kind: string;
  key: string;
  label: string;
  properties: Record<string, unknown>;
  first_seen_scan_id: string;
  last_seen_scan_id: string;
}

export interface GraphEdge {
  edge_id: string;
  source_id: string;
  target_id: string;
  relation: string;
  evidence_type: string;
  source_uri: string;
  path?: string | null;
  line_start?: number | null;
  line_end?: number | null;
  rule_id?: string | null;
  limitations: string[];
  properties: Record<string, unknown>;
}

export interface GraphImpactView {
  project_id: string;
  focus_node_id: string;
  direction: 'callers' | 'callees' | 'both';
  requested_depth: number;
  actual_depth: number;
  counts: { nodes: number; edges: number };
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
  unresolved_call_sites: number;
  ambiguous_call_sites: number;
}

export interface GraphView {
  project_id: string;
  built_from_scan?: string | null;
  built_at?: string | null;
  focus_node_id?: string | null;
  depth?: number | null;
  counts: {
    nodes: number;
    edges: number;
    matched_nodes: number;
    matched_edges: number;
    by_kind: Record<string, number>;
    by_relation: Record<string, number>;
  };
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
  limitation: string;
}

export type PolicyProfile = 'pqc' | 'guomi' | 'pqc+guomi';

export interface DualAssessmentRequest {
  profile: PolicyProfile;
  pqc_context?: PQCContextInput | null;
  guomi_context?: GuomiContextInput | null;
}

export type ComparisonOutcome =
  | 'complementary'
  | 'alternative'
  | 'hybrid_review'
  | 'single_target'
  | 'already_multi_target'
  | 'no_action'
  | 'unknown';

export type DifferenceDimension =
  | 'candidate'
  | 'interface'
  | 'certificate'
  | 'protocol'
  | 'key_management'
  | 'data_format'
  | 'deployment';

export interface TargetCandidateSummary {
  algorithm_id: string;
  parameter_sets: string[];
  role: string | null;
}

export interface TargetOption {
  target: 'pqc' | 'guomi';
  assessment_id: string;
  verdict: string;
  exposure: string;
  candidates: TargetCandidateSummary[];
  unknowns: string[];
}

export interface AssessmentDifference {
  dimension: DifferenceDimension;
  pqc_summary: string[];
  guomi_summary: string[];
  shared: string[];
  difference: string;
}

export interface SharedPrerequisite {
  prerequisite_id: string;
  description: string;
  dimensions: DifferenceDimension[];
  pqc_rule_ids: string[];
  guomi_rule_ids: string[];
}

export interface PlanConflict {
  conflict_id: string;
  kind: string;
  severity: 'blocking' | 'review';
  description: string;
  pqc_rule_ids: string[];
  guomi_rule_ids: string[];
  resolution: string;
}

export interface MixedSchemeAnalysis {
  scheme_id: string;
  pattern: string;
  asset_id: string;
  status: 'review_required';
  pqc_algorithm_ids: string[];
  guomi_algorithm_ids: string[];
  protocol_basis: PQCReference[];
  required_security_evidence: string[];
  protocol_requirements: string[];
  limitations: string[];
  automatic_activation: false;
  safe_to_enable: false;
}

export interface AssetComparison {
  comparison_id: string;
  asset_id: string;
  profile: 'pqc+guomi';
  outcome: ComparisonOutcome;
  options: TargetOption[];
  differences: AssessmentDifference[];
  shared_prerequisites: SharedPrerequisite[];
  conflicts: PlanConflict[];
  unknowns: string[];
  mixed_schemes: MixedSchemeAnalysis[];
  requires_manual_decision: true;
  rationale: string[];
  limitations: string[];
}

export interface DualAssetAssessment {
  dual_id: string;
  asset_id: string;
  asset: CryptoAsset;
  profile: PolicyProfile;
  pqc: PQCAssessment | null;
  guomi: GuomiAssessment | null;
  comparison: AssetComparison | null;
  limitations: string[];
}

export interface DualProjectAssessmentPage {
  project_id: string;
  profile: PolicyProfile;
  status: 'evaluated';
  pqc_rule_pack_id: string | null;
  pqc_rule_pack_version: string | null;
  guomi_rule_pack_id: string | null;
  guomi_rule_pack_version: string | null;
  pqc_context_scope: 'default' | 'provided' | 'not_selected';
  guomi_context_scope: 'default' | 'provided' | 'not_selected';
  total: number;
  returned: number;
  limit: number;
  offset: number;
  items: DualAssetAssessment[];
  outcome_counts: Record<string, number>;
  conflict_counts: Record<string, number>;
  mixed_scheme_count: number;
  compliance_claimed: false;
  limitation: string;
}

export type TaskTarget = 'pqc' | 'guomi' | 'shared';
export type TaskPhase = 'context' | 'review' | 'design' | 'handoff';
export type TaskKind =
  | 'shared_prerequisite'
  | 'candidate_review'
  | 'conflict_gate'
  | 'protocol_proof'
  | 'design'
  | 'handoff'
  | 'combined_review';
export type TaskStatus = 'not_started' | 'blocked' | 'in_progress' | 'done' | 'not_applicable';
export type PlanStatus =
  'needs_decision' | 'decision_in_progress' | 'decisions_recorded' | 'blocked_by_evidence';
export type DecisionOutcome = 'accepted' | 'rejected';

export interface TaskTrace {
  profile: 'pqc' | 'guomi';
  assessment_id: string;
  rule_id: string;
  rule_version: number;
  rule_pack_id: string;
  rule_pack_version: string;
  candidate_ids: string[];
}

export interface PlanTaskSource {
  asset_id: string;
  algorithm_id: string;
  usage_type: string;
  component_id: string | null;
  library_id: string | null;
  protocol_id: string | null;
  traces: TaskTrace[];
  impacted_components: string[];
}

export interface TaskBlocker {
  blocker_id: string;
  kind: 'unknown_fact' | 'conflict' | 'protocol_proof' | 'manual_decision';
  description: string;
  rule_ids: string[];
  required_evidence: string[];
}

export type BlockerResolvedBy = 'validation_run' | 'manual';

export interface BlockerClosure {
  closure_id: string;
  project_id: string;
  plan_id: string;
  plan_version: number;
  task_id: string;
  blocker_id: string;
  resolved_by: BlockerResolvedBy;
  run_id: string | null;
  run_digest: string | null;
  run_status: string | null;
  note: string;
  owner: string;
  created_at: string;
  updated_at: string;
}

export interface PlanTask {
  task_id: string;
  plan_version: number;
  asset_id: string;
  target: TaskTarget;
  phase: TaskPhase;
  kind: TaskKind;
  title: string;
  description: string;
  source: PlanTaskSource;
  depends_on: string[];
  blockers: TaskBlocker[];
  requires_manual_decision: true;
}

export interface PlanDecision {
  decision_id: string;
  project_id: string;
  plan_id: string;
  plan_version: number;
  task_id: string;
  decision: DecisionOutcome;
  reason: string;
  owner: string;
  status: TaskStatus;
  decided_at: string;
  updated_at: string;
}

export interface TaskDecisionState {
  task_id: string;
  decision: PlanDecision | null;
  effective_status: TaskStatus;
  unmet_dependencies: string[];
  rejected_ancestors: string[];
  active_blockers: TaskBlocker[];
  resolved_blockers: TaskBlocker[];
  blocker_closures: BlockerClosure[];
}

export interface PlanSummary {
  assets_total: number;
  comparable_assets: number;
  actionable_assets: number;
  tasks_total: number;
  tasks_by_target: Record<string, number>;
  tasks_by_phase: Record<string, number>;
  conflicts_blocking: number;
  conflicts_review: number;
  unknown_assets: number;
  mixed_schemes: number;
  impact_components: number;
  decisions_accepted: number;
  decisions_rejected: number;
}

export interface MigrationPlanPage {
  plan_id: string;
  project_id: string;
  plan_version: number;
  profile: PolicyProfile;
  plan_status: PlanStatus;
  generated_at: string;
  input_digest: string;
  migration_rule_pack_id: string;
  migration_rule_pack_version: string;
  pqc_rule_pack_id: string | null;
  pqc_rule_pack_version: string | null;
  guomi_rule_pack_id: string | null;
  guomi_rule_pack_version: string | null;
  pqc_context_scope: 'default' | 'provided' | 'not_selected';
  guomi_context_scope: 'default' | 'provided' | 'not_selected';
  summary: PlanSummary;
  total: number;
  returned: number;
  limit: number;
  offset: number;
  items: PlanTask[];
  task_states: TaskDecisionState[];
  decisions: PlanDecision[];
  blockers_open: number;
  blockers_closed: number;
  limitations: string[];
}

export interface MigrationPlanTaskStates {
  page: MigrationPlanPage;
  task_states: TaskDecisionState[];
}

export interface BlockerCloseRequest {
  resolved_by: BlockerResolvedBy;
  run_id?: string | null;
  note?: string | null;
  owner: string;
}

export interface BlockerUpdateResponse {
  closure: BlockerClosure | null;
  task_state: TaskDecisionState;
  plan_status: PlanStatus;
}

export interface ImpactNode {
  node_id: string;
  kind: 'asset' | 'component' | 'library' | 'protocol' | 'source' | 'task';
  label: string;
  asset_id: string | null;
  task_id: string | null;
  target: TaskTarget | null;
}

export interface ImpactEdge {
  edge_id: string;
  source_id: string;
  target_id: string;
  relation: 'affects' | 'has_task';
}

export interface ImpactGraph {
  nodes: ImpactNode[];
  edges: ImpactEdge[];
  truncated: boolean;
  asset_count: number;
  component_count: number;
  limitation: string;
}

export interface MigrationPlan {
  plan_id: string;
  project_id: string;
  plan_version: number;
  profile: PolicyProfile;
  status: 'needs_decision';
  migration_rule_pack_id: string;
  migration_rule_pack_version: string;
  pqc_context_scope: 'default' | 'provided' | 'not_selected';
  guomi_context_scope: 'default' | 'provided' | 'not_selected';
  generated_at: string;
  input_digest: string;
  assessment: DualProjectAssessmentPage;
  tasks: PlanTask[];
  edges: Array<{
    edge_id: string;
    source_task_id: string;
    target_task_id: string;
    relation: 'depends_on';
  }>;
  topological_order: string[];
  impact_graph: ImpactGraph;
  summary: PlanSummary;
  limitations: string[];
  decisions: PlanDecision[];
}

export interface MigrationPlanView {
  plan: MigrationPlan;
  plan_status: PlanStatus;
  task_states: TaskDecisionState[];
  decisions: PlanDecision[];
}

export interface MigrationPlanListItem {
  plan_id: string;
  plan_version: number;
  profile: PolicyProfile;
  input_digest: string;
  generated_at: string;
  summary: PlanSummary;
}

export interface TaskDecisionRequest {
  decision: DecisionOutcome;
  reason: string;
  owner: string;
  status: TaskStatus;
}

export interface BatchTaskDecisionRequest extends TaskDecisionRequest {
  task_ids: string[];
}

export interface DecisionUpdateResponse {
  decision: PlanDecision;
  task_state: TaskDecisionState;
  plan_status: PlanStatus;
}

export interface BatchDecisionResponse {
  applied: number;
  decisions_total: number;
  plan_status: PlanStatus;
}

export type ValidationStatus =
  'not_started' | 'running' | 'passed' | 'failed' | 'partial' | 'not_applicable';

export type ValidationTestType = 'signature' | 'encryption' | 'kem' | 'protocol_handshake';

export type ValidationAdapterId = 'openssl' | 'gmssl' | 'tongsuo' | 'liboqs';

export interface CommandRecord {
  purpose: string;
  argv: string[];
  exit_code: number | null;
  expected_exit_code: number | null;
  outcome: 'success' | 'expected_failure' | 'unexpected_failure' | 'timeout';
  timed_out: boolean;
  stdout_digest: string | null;
  stderr_digest: string | null;
  stdout_summary: string;
  stderr_summary: string;
}

export interface ValidationCheck {
  check_id: string;
  description: string;
  passed: boolean;
  observed: string;
}

export interface ToolCapability {
  adapter_id: ValidationAdapterId;
  display_name: string;
  executable: string | null;
  version: string | null;
  status: 'available' | 'missing' | 'unsupported' | 'error';
  signature_algorithms: string[];
  kem_algorithms: string[];
  supported_tests: ValidationTestType[];
  probe_commands: CommandRecord[];
  limitations: string[];
  detected_at: string;
}

export interface ValidationInput {
  input_revision: string;
  message_digest: string;
  message_length: number;
}

export interface ValidationTarget {
  asset_id: string;
  source_algorithm: string;
  usage_type: string;
  target_family: string;
  parameter_set: string;
}

export interface ValidationScope {
  covered_cases: string[];
  not_covered: string[];
  statement: string;
  system_security_claimed: false;
}

export interface ValidationEnvironment {
  platform: {
    system: string;
    release: string;
    machine: string;
    python_version: string;
  };
  captured_at: string;
  tools: ToolCapability[];
  notes: string[];
}

export interface ScanAssetRef {
  asset_id: string;
  algorithm_id: string;
  usage_type: string;
  paths: string[];
}

export interface ScanMigrationPair {
  source: ScanAssetRef;
  target: ScanAssetRef;
  shared_paths: string[];
}

export interface ScanComparison {
  before_scan_id: string;
  after_scan_id: string;
  before_status: string;
  after_status: string;
  migrated: ScanMigrationPair[];
  remaining: ScanAssetRef[];
  uncovered: ScanAssetRef[];
  new: ScanAssetRef[];
  removed: ScanAssetRef[];
  coverage_complete: boolean;
  limitations: string[];
  computed_at: string;
}

export interface ScanComparisonSummary {
  before_scan_id: string;
  after_scan_id: string;
  before_status: string;
  after_status: string;
  coverage_complete: boolean;
  counts: Record<string, number>;
  limitations: string[];
}

export interface ValidationTaskView {
  validation_task_id: string;
  plan_task_id: string;
  asset_id: string;
  plan_target: string;
  plan_task_kind: string;
  template_id: string;
  test_type: ValidationTestType | null;
  target: ValidationTarget | null;
  status: ValidationStatus;
  evidence_status: ValidationStatus;
  latest_run_id: string | null;
  run_count: number;
  reason: string | null;
  scope: ValidationScope;
  limitations: string[];
}

export interface ValidationPlanView {
  project_id: string;
  plan_id: string;
  plan_version: number;
  generated_at: string;
  tasks: ValidationTaskView[];
  summary: {
    total: number;
    status_counts: Record<string, number>;
    evidence_counts: Record<string, number>;
  };
  tools: ToolCapability[];
  scope: ValidationScope;
  limitations: string[];
}

export interface ValidationRunRecord {
  run_id: string;
  validation_task_id: string;
  project_id: string;
  plan_id: string;
  plan_version: number;
  task_id: string;
  template_id: string;
  test_type: ValidationTestType | null;
  adapter_id: ValidationAdapterId;
  target: ValidationTarget | null;
  status: ValidationStatus;
  evidence_status: ValidationStatus;
  input: ValidationInput | null;
  environment: ValidationEnvironment;
  commands: CommandRecord[];
  checks: ValidationCheck[];
  scope: ValidationScope;
  limitations: string[];
  network_target: {
    host: string;
    port: number;
    server_name: string | null;
    authorization: true;
  } | null;
  comparison: ScanComparisonSummary | null;
  result_summary: string;
  error: string | null;
  log_digest: string;
  started_at: string;
  finished_at: string | null;
}

export interface ValidationTaskDetail {
  task: ValidationTaskView;
  runs: ValidationRunRecord[];
}

export interface ValidationReport {
  project_id: string;
  plan_id: string;
  plan_version: number;
  generated_at: string;
  plan_view: ValidationPlanView;
  runs: ValidationRunRecord[];
  tools: ToolCapability[];
  limitations: string[];
}

export interface ValidationRunRequest {
  adapter?: 'auto' | ValidationAdapterId;
  before_scan_id?: string | null;
  after_scan_id?: string | null;
  refresh_tools?: boolean;
  network_authorized?: boolean;
  network_host?: string | null;
  network_port?: number | null;
  network_server_name?: string | null;
}
