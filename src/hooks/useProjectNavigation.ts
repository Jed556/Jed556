import { useCallback, useEffect, useState } from 'react';
import { flatProjects, type FlatProject } from '../data/projects';
import { scrollManager } from '../utils/ScrollManager';

interface Viewer {
  project: FlatProject;
  currentIndex: number;
  direction: number;
  transitionId: number;
  covered: boolean;
}

function pageCount(project: FlatProject) {
  return project.fullResPreviews?.length ?? project.previews?.length ?? 0;
}

function openViewer(project: FlatProject, currentIndex = 0): Viewer {
  return { project, currentIndex, direction: 1, transitionId: 0, covered: false };
}

function readViewer(): Viewer | null {
  const [section, query] = window.location.hash.split('?');
  if (section !== '#3') return null;
  const params = new URLSearchParams(query);
  const id = params.get('id');
  const project = flatProjects.find(item => item.id === id);
  if (!project) return null;
  const value = params.get('p') ?? '';
  const page = /^\d+$/.test(value) ? Number(value) : 1;
  return openViewer(project, page >= 1 && page <= pageCount(project) ? page - 1 : 0);
}

function writeHash(viewer: Viewer | null) {
  let hash = `#${scrollManager.currentSection + 1}`;
  if (viewer && hash === '#3') {
    const params = new URLSearchParams({ id: viewer.project.id });
    if (pageCount(viewer.project) > 1) params.set('p', String(viewer.currentIndex + 1));
    hash += `?${params}`;
  }
  if (window.location.hash !== hash) {
    window.history.replaceState(window.history.state, '', hash);
  }
}

function move(viewer: Viewer, step: number): Viewer {
  const count = pageCount(viewer.project);
  if (!step || count < 2) return viewer;
  return {
    ...viewer,
    currentIndex: (viewer.currentIndex + step + count) % count,
    direction: Math.sign(step),
    // A wrapped slide may still be exiting when we reach it again.
    transitionId: viewer.transitionId + 1,
  };
}

export function useProjectNavigation() {
  const [viewer, setViewer] = useState(readViewer);
  const openProject = useCallback((index: number) => setViewer(openViewer(flatProjects[index])), []);

  useEffect(() => {
    let section = scrollManager.currentSection;
    writeHash(viewer);

    const restore = () => {
      section = scrollManager.currentSection;
      const next = readViewer();
      writeHash(next);
      setViewer(current => current && next?.project === current.project
        ? move(current, next.currentIndex - current.currentIndex)
        : next);
    };

    const onScroll = () => {
      if (section !== scrollManager.currentSection) {
        section = scrollManager.currentSection;
        writeHash(null);
      }
      if (viewer && (section !== 2 || Math.abs(scrollManager.scrollValue - 2) > 0.4)) {
        setViewer(null);
      }
    };
    window.addEventListener('hashchange', restore);
    scrollManager.addEventListener('scrollUpdate', onScroll);
    return () => {
      window.removeEventListener('hashchange', restore);
      scrollManager.removeEventListener('scrollUpdate', onScroll);
    };
  }, [viewer]);

  return {
    viewer,
    openProject,
    closeProject: () => setViewer(null),
    moveSlide: (step: number) => setViewer(current => current && move(current, step)),
    onCovered: () => setViewer(current => current && current.project === viewer?.project && !current.covered
      ? { ...current, covered: true } : current),
  };
}
