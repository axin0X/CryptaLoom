import { useCallback, useMemo, useState, type ReactNode } from 'react';
import { api } from './api';
import { useAsync } from './hooks/useAsync';
import { ProjectScopeContext, type ProjectScopeValue } from './project-scope-context';
import type { Project } from './types';

const EMPTY_PROJECTS: Project[] = [];

function projectFromHash(): string {
  const query = window.location.hash.split('?')[1] ?? '';
  return new URLSearchParams(query).get('project') ?? '';
}

/**
 * One project selection for the whole workspace.
 *
 * The provider is optional at the page level: page-level tests render a page
 * without the shell, in which case a page falls back to its own project
 * selector and request. In the application the provider owns the list and the
 * sidebar/topbar selection, so navigating between assessment pages does not
 * make the user choose again.
 */
export function ProjectScopeProvider({ children }: { readonly children: ReactNode }) {
  const loader = useCallback(() => api.projects.list(), []);
  const { data, error, loading, reload } = useAsync(loader);
  const [selectedProjectId, setSelectedProjectId] = useState(projectFromHash);
  const projects = data ?? EMPTY_PROJECTS;

  const selectProject = useCallback((projectId: string) => {
    setSelectedProjectId(projectId);
  }, []);

  const value = useMemo<ProjectScopeValue>(
    () => ({
      projects,
      selectedProjectId,
      loading,
      error,
      selectProject,
      reloadProjects: reload,
    }),
    [error, loading, projects, reload, selectProject, selectedProjectId],
  );

  return <ProjectScopeContext.Provider value={value}>{children}</ProjectScopeContext.Provider>;
}
