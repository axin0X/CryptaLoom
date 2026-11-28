/** Thin typed client for the local API.
 *
 * The UI never invents data: every number shown by a page comes from one of
 * these calls. A failed call surfaces an error state, never a placeholder
 * value that could be mistaken for a real measurement.
 */
import { getDesktopBridge } from './desktop';
import type {
  ActionResponse,
  AssetDetail,
  AssetList,
  AssetQuery,
  BatchDecisionResponse,
  BatchTaskDecisionRequest,
  BenchmarkStatus,
  BlockerCloseRequest,
  BlockerUpdateResponse,
  CbomEnvelope,
  DecisionUpdateResponse,
  DualAssessmentRequest,
  DualProjectAssessmentPage,
  GraphImpactView,
  GraphView,
  GuomiContextInput,
  GuomiEvidenceReport,
  GuomiProjectAssessment,
  GuomiStandardCatalog,
  Health,
  MigrationPlanListItem,
  MigrationPlanPage,
  MigrationPlanTaskStates,
  MigrationPlanView,
  PQCContextInput,
  PQCProjectAssessment,
  Project,
  RestoreResponse,
  RuleCatalog,
  RuleValidation,
  ScanComparison,
  ScanConfig,
  ScanEntries,
  ScanFindings,
  ScanPage,
  ScanRun,
  SettingsValues,
  Summary,
  TaskDecisionRequest,
  ToolCapability,
  ValidationPlanView,
  ValidationReport,
  ValidationRunRecord,
  ValidationRunRequest,
  ValidationTaskDetail,
} from './types';

const desktopBridge = getDesktopBridge();
const BASE = desktopBridge?.apiBaseUrl ?? '/api';

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

/** Read the body as `unknown` so the caller stays responsible for its shape. */
async function readJson(response: Response): Promise<unknown> {
  if (response.status === 204) return undefined;
  return await response.json();
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...init,
    });
  } catch (error) {
    throw new ApiError(0, `无法连接本地服务：${(error as Error).message}`);
  }
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body: unknown = await response.json();
      if (body && typeof body === 'object' && 'detail' in body) {
        detail = String(body.detail);
      }
    } catch {
      // keep the status line when the body is not JSON
    }
    throw new ApiError(response.status, detail);
  }
  return (await readJson(response)) as T;
}

async function requestBlob(path: string): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, { headers: { Accept: 'application/vnd.sqlite3' } });
  } catch (error) {
    throw new ApiError(0, `无法连接本地服务：${(error as Error).message}`);
  }
  if (!response.ok) throw new ApiError(response.status, `备份失败：${response.statusText}`);
  return await response.blob();
}

function queryString(values: Record<string, string | number | boolean | undefined>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== '') params.set(key, String(value));
  }
  const encoded = params.toString();
  return encoded ? `?${encoded}` : '';
}

export const api = {
  health: () => request<Health>('/health'),
  summary: () => request<Summary>('/summary'),
  benchmark: () => request<BenchmarkStatus>('/benchmark'),
  rules: {
    list: () => request<RuleCatalog>('/rules'),
    validate: () =>
      request<RuleValidation>('/rules/validate', {
        method: 'POST',
      }),
  },
  standards: {
    guomi: () => request<GuomiStandardCatalog>('/standards/guomi'),
  },

  projects: {
    list: () => request<Project[]>('/projects'),
    get: (projectId: string) => request<Project>(`/projects/${projectId}`),
    create: (rootPath: string, name?: string) =>
      request<Project>('/projects', {
        method: 'POST',
        body: JSON.stringify({ root_path: rootPath, name: name || null }),
      }),
    update: (projectId: string, patch: { name?: string; root_path?: string }) =>
      request<Project>(`/projects/${projectId}`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      }),
    compare: (projectId: string, beforeScanId: string, afterScanId: string, planVersion?: number) =>
      request<ScanComparison>(`/projects/${projectId}/validation/compare`, {
        method: 'POST',
        body: JSON.stringify({
          before_scan_id: beforeScanId,
          after_scan_id: afterScanId,
          plan_version: planVersion ?? null,
        }),
      }),
    remove: (projectId: string) => request<void>(`/projects/${projectId}`, { method: 'DELETE' }),
    updateConfig: (projectId: string, scanConfig: ScanConfig) =>
      request<Project>(`/projects/${projectId}/scan-config`, {
        method: 'PUT',
        body: JSON.stringify({ scan_config: scanConfig }),
      }),
    graph: (
      projectId: string,
      options: {
        kind?: string | undefined;
        relation?: string | undefined;
        focus?: string | undefined;
        depth?: number | undefined;
      } = {},
    ) =>
      request<GraphView>(
        `/projects/${projectId}/graph${queryString({
          ...options,
          node_limit: 400,
          edge_limit: 800,
        })}`,
      ),
    graphImpact: (
      projectId: string,
      nodeId: string,
      options: {
        direction?: 'callers' | 'callees' | 'both' | undefined;
        depth?: number | undefined;
      } = {},
    ) =>
      request<GraphImpactView>(
        `/projects/${projectId}/graph/impact/${encodeURIComponent(nodeId)}${queryString({
          direction: options.direction ?? 'both',
          depth: options.depth ?? 3,
          node_limit: 200,
          edge_limit: 400,
        })}`,
      ),
    assessPqc: (projectId: string, context: PQCContextInput, limit = 50, offset = 0) =>
      request<PQCProjectAssessment>(
        `/projects/${projectId}/assessments/pqc${queryString({ limit, offset })}`,
        {
          method: 'POST',
          body: JSON.stringify(context),
        },
      ),
    assessGuomi: (projectId: string, context: GuomiContextInput, limit = 50, offset = 0) =>
      request<GuomiProjectAssessment>(
        `/projects/${projectId}/assessments/guomi${queryString({ limit, offset })}`,
        {
          method: 'POST',
          body: JSON.stringify(context),
        },
      ),
    assessGuomiEvidence: (projectId: string, level: 3 | 4 = 3) =>
      request<GuomiEvidenceReport>(
        `/projects/${projectId}/assessments/guomi-evidence${queryString({ level })}`,
        { method: 'POST' },
      ),
    assessCombined: (
      projectId: string,
      requestBody: DualAssessmentRequest,
      limit = 50,
      offset = 0,
    ) =>
      request<DualProjectAssessmentPage>(
        `/projects/${projectId}/assessments/combined${queryString({ limit, offset })}`,
        {
          method: 'POST',
          body: JSON.stringify(requestBody),
        },
      ),
    createMigrationPlan: (
      projectId: string,
      requestBody: DualAssessmentRequest & { plan_version: number },
      limit = 50,
      offset = 0,
    ) =>
      request<MigrationPlanPage>(
        `/projects/${projectId}/migration-plans${queryString({ limit, offset })}`,
        {
          method: 'POST',
          body: JSON.stringify(requestBody),
        },
      ),
    migrationPlans: (projectId: string) =>
      request<MigrationPlanListItem[]>(`/projects/${projectId}/migration-plans`),
    migrationPlanPage: (projectId: string, planVersion: number, limit = 50, offset = 0) =>
      request<MigrationPlanPage>(
        `/projects/${projectId}/migration-plans/${planVersion}${queryString({ limit, offset })}`,
      ),
    migrationPlanTaskStates: async (
      projectId: string,
      planVersion: number,
      pageSize = 500,
    ): Promise<MigrationPlanTaskStates> => {
      let page = await request<MigrationPlanPage>(
        `/projects/${projectId}/migration-plans/${planVersion}${queryString({
          limit: pageSize,
          offset: 0,
        })}`,
      );
      const taskStates = [...page.task_states];
      let offset = page.returned;
      while (offset < page.total && page.returned > 0) {
        page = await request<MigrationPlanPage>(
          `/projects/${projectId}/migration-plans/${planVersion}${queryString({
            limit: pageSize,
            offset,
          })}`,
        );
        taskStates.push(...page.task_states);
        offset += page.returned;
      }
      return { page, task_states: taskStates };
    },
    migrationPlanSnapshot: (projectId: string, planVersion: number) =>
      request<MigrationPlanView>(`/projects/${projectId}/migration-plans/${planVersion}/snapshot`),
    decideMigrationTask: (
      projectId: string,
      planVersion: number,
      taskId: string,
      decision: TaskDecisionRequest,
    ) =>
      request<DecisionUpdateResponse>(
        `/projects/${projectId}/migration-plans/${planVersion}/tasks/${taskId}/decision`,
        {
          method: 'PUT',
          body: JSON.stringify(decision),
        },
      ),
    decideMigrationTasks: (
      projectId: string,
      planVersion: number,
      decision: BatchTaskDecisionRequest,
    ) =>
      request<BatchDecisionResponse>(
        `/projects/${projectId}/migration-plans/${planVersion}/decisions/batch`,
        {
          method: 'POST',
          body: JSON.stringify(decision),
        },
      ),
    closeMigrationBlocker: (
      projectId: string,
      planVersion: number,
      taskId: string,
      blockerId: string,
      requestBody: BlockerCloseRequest,
    ) =>
      request<BlockerUpdateResponse>(
        `/projects/${projectId}/migration-plans/${planVersion}/tasks/${taskId}/blockers/${blockerId}/close`,
        {
          method: 'POST',
          body: JSON.stringify(requestBody),
        },
      ),
    reopenMigrationBlocker: (
      projectId: string,
      planVersion: number,
      taskId: string,
      blockerId: string,
    ) =>
      request<BlockerUpdateResponse>(
        `/projects/${projectId}/migration-plans/${planVersion}/tasks/${taskId}/blockers/${blockerId}/close`,
        { method: 'DELETE' },
      ),
    migrationReportUrl: (projectId: string, planVersion: number, format: 'json' | 'html') =>
      `${BASE}/projects/${projectId}/migration-plans/${planVersion}/report?format=${format}`,
  },

  validation: {
    tools: (refresh = false) =>
      request<ToolCapability[]>(`/validation/tools${queryString({ refresh })}`),
    plan: (projectId: string, planVersion: number, refreshTools = false) =>
      request<ValidationPlanView>(
        `/projects/${projectId}/validation-plans/${planVersion}${queryString({
          refresh_tools: refreshTools,
        })}`,
      ),
    task: (projectId: string, planVersion: number, taskId: string) =>
      request<ValidationTaskDetail>(
        `/projects/${projectId}/validation-plans/${planVersion}/tasks/${taskId}`,
      ),
    run: (
      projectId: string,
      planVersion: number,
      taskId: string,
      requestBody: ValidationRunRequest = {},
    ) =>
      request<ValidationRunRecord>(
        `/projects/${projectId}/validation-plans/${planVersion}/tasks/${taskId}/run`,
        {
          method: 'POST',
          body: JSON.stringify(requestBody),
        },
      ),
    runs: (projectId: string, planVersion: number) =>
      request<ValidationRunRecord[]>(`/projects/${projectId}/validation-plans/${planVersion}/runs`),
    reportUrl: (projectId: string, planVersion: number) =>
      `${BASE}/projects/${projectId}/validation-plans/${planVersion}/report`,
    report: (projectId: string, planVersion: number) =>
      request<ValidationReport>(`/projects/${projectId}/validation-plans/${planVersion}/report`),
  },

  scans: {
    list: (projectId?: string, limit = 50, offset = 0) => {
      const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      if (projectId) query.set('project_id', projectId);
      return request<ScanRun[]>(`/scans?${query.toString()}`);
    },
    page: (projectId?: string, limit = 50, offset = 0) => {
      const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      if (projectId) query.set('project_id', projectId);
      return request<ScanPage>(`/scans/page?${query.toString()}`);
    },
    start: (projectId: string) =>
      request<ScanRun>(`/projects/${projectId}/scans`, { method: 'POST' }),
    get: (scanId: string) => request<ScanRun>(`/scans/${scanId}`),
    cancel: (scanId: string) => request<ScanRun>(`/scans/${scanId}/cancel`, { method: 'POST' }),
    remove: (scanId: string) => request<void>(`/scans/${scanId}`, { method: 'DELETE' }),
    entries: (scanId: string, entryType?: string, limit = 50, offset = 0) => {
      const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      if (entryType) query.set('entry_type', entryType);
      return request<ScanEntries>(`/scans/${scanId}/entries?${query.toString()}`);
    },
    findings: (scanId: string, limit = 50, offset = 0) => {
      const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      return request<ScanFindings>(`/scans/${scanId}/findings?${query.toString()}`);
    },
    cbom: (scanId: string) => request<CbomEnvelope>(`/scans/${scanId}/cbom`),
    scanReportUrl: (scanId: string, format: 'json' | 'html' | 'sarif' | 'cbom') =>
      `${BASE}/scans/${scanId}/report?format=${format}`,
    cbomReportUrl: (scanId: string) => `${BASE}/scans/${scanId}/report?format=cbom`,
    sarifReportUrl: (scanId: string) => `${BASE}/scans/${scanId}/report?format=sarif`,
  },

  assets: {
    list: (query: AssetQuery = {}) => request<AssetList>(`/assets${queryString({ ...query })}`),
    detail: (assetId: string) => request<AssetDetail>(`/assets/${assetId}`),
    review: (assetIds: string[], reviewStatus: string) =>
      request<{ updated: number; items: AssetList['items'] }>('/assets/review', {
        method: 'PUT',
        body: JSON.stringify({ asset_ids: assetIds, review_status: reviewStatus }),
      }),
  },

  settings: {
    get: () => request<SettingsValues>('/settings'),
    put: (key: string, value: unknown) =>
      request<SettingsValues>('/settings', {
        method: 'PUT',
        body: JSON.stringify({ key, value }),
      }),
  },

  admin: {
    backup: () => requestBlob('/admin/backup'),
    restore: (file: File) =>
      request<RestoreResponse>('/admin/restore?confirm=true', {
        method: 'POST',
        headers: { 'Content-Type': 'application/octet-stream' },
        body: file,
      }),
    clearData: () =>
      request<ActionResponse>('/admin/clear-data', {
        method: 'POST',
        body: JSON.stringify({ confirm: true }),
      }),
    shutdown: () => request<ActionResponse>('/admin/shutdown', { method: 'POST' }),
  },
};
