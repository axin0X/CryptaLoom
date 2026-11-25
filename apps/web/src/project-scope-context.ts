import { createContext, useContext } from 'react';
import type { Project } from './types';

export interface ProjectScopeValue {
  readonly projects: Project[];
  readonly selectedProjectId: string;
  readonly loading: boolean;
  readonly error: string | null;
  readonly selectProject: (projectId: string) => void;
  readonly reloadProjects: () => void;
}

export const ProjectScopeContext = createContext<ProjectScopeValue | null>(null);

/** `null` means the page is rendered outside the application shell (tests). */
export function useOptionalProjectScope(): ProjectScopeValue | null {
  return useContext(ProjectScopeContext);
}

export function useProjectScope(): ProjectScopeValue {
  const scope = useContext(ProjectScopeContext);
  if (!scope) throw new Error('useProjectScope must be used inside ProjectScopeProvider');
  return scope;
}
