import { useCallback, useEffect, useState } from 'react';
import { flatProjects, type FlatProject } from '../data/projects';
import { scrollManager } from '../utils/ScrollManager';
import { useScrollState } from '../utils/useScrollState';

interface Viewer {
  project: FlatProject;
  currentIndex: number;
  direction: number;
  transitionId: number;
  covered: boolean;
  imageOpen: boolean;
}

function pageCount(project: FlatProject) {
  return project.fullResPreviews?.length ?? project.previews?.length ?? 0;
}

function isImageSlide(project: FlatProject, index: number) {
  const previews = project.fullResPreviews ?? project.previews ?? [];
  const src = previews[index];
  return Boolean(src) && !/\.(mp4|webm|ogg)$/i.test(src) && !src.includes('youtube.com') && !src.includes('youtu.be');
}

function openViewer(project: FlatProject, currentIndex = 0, imageOpen = false): Viewer {
  return {
    project,
    currentIndex,
    direction: 1,
    transitionId: 0,
    covered: false,
    imageOpen: imageOpen && isImageSlide(project, currentIndex),
  };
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
  return openViewer(project, page >= 1 && page <= pageCount(project) ? page - 1 : 0, params.has('v'));
}

function writeHash(viewer: Viewer | null, mode: 'push' | 'replace') {
  let hash = `#${scrollManager.destinationSection + 1}`;
  if (viewer && hash === '#3') {
    const params = new URLSearchParams({ id: viewer.project.id });
    if (pageCount(viewer.project) > 1) params.set('p', String(viewer.currentIndex + 1));
    hash += `?${params}${viewer.imageOpen ? '&v' : ''}`;
  }
  if (window.location.hash !== hash) {
    if (mode === 'push') window.history.pushState(window.history.state, '', hash);
    else window.history.replaceState(window.history.state, '', hash);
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
    imageOpen: false,
  };
}

export function useProjectNavigation() {
  const [viewer, setViewer] = useState(readViewer);
  const nearGallery = useScrollState(state => Math.abs(state.scrollValue - 2) <= 0.4);

  const openProject = useCallback((index: number) => {
    if (scrollManager.destinationSection !== 2) return;
    const next = openViewer(flatProjects[index]);
    writeHash(next, 'push');
    setViewer(next);
  }, []);

  const closeProject = useCallback(() => {
    writeHash(null, 'push');
    setViewer(null);
  }, []);

  useEffect(() => {
    const restore = () => {
      const next = readViewer();
      // Normalize deep links without creating another stop or dropping Forward.
      writeHash(next, 'replace');
      setViewer(current => current && next?.project === current.project
        ? { ...move(current, next.currentIndex - current.currentIndex), imageOpen: next.imageOpen }
        : next);
    };

    restore();
    window.addEventListener('popstate', restore);
    window.addEventListener('hashchange', restore);
    scrollManager.addEventListener('sectionChange', closeProject);
    return () => {
      window.removeEventListener('popstate', restore);
      window.removeEventListener('hashchange', restore);
      scrollManager.removeEventListener('sectionChange', closeProject);
    };
  }, [closeProject]);

  return {
    // Let the camera reach the gallery before the sheet covers and pauses it.
    viewer: nearGallery ? viewer : null,
    openProject,
    closeProject,
    moveSlide: (step: number) => {
      if (!viewer) return;
      const next = move(viewer, step);
      writeHash(next, 'replace');
      setViewer(next);
    },
    setImageOpen: (open: boolean) => {
      if (!viewer) return;
      const imageOpen = open && isImageSlide(viewer.project, viewer.currentIndex);
      if (viewer.imageOpen === imageOpen) return;
      const next = { ...viewer, imageOpen };
      writeHash(next, 'push');
      setViewer(next);
    },
    onCovered: () => setViewer(current => current && current.project === viewer?.project && !current.covered
      ? { ...current, covered: true } : current),
  };
}
