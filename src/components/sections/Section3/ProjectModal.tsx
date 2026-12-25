import React, { useEffect, useRef, useState } from 'react';
import type { FlatProject } from '../../../data/projects';
import { motion, AnimatePresence, useIsPresent, usePresence, useReducedMotion } from 'framer-motion';
import { X, ChevronLeft, ChevronRight, ExternalLink } from 'lucide-react';
import { CustomYouTubePlayer } from './CustomYouTubePlayer';
import { ImageViewer } from './ImageViewer';

import './ProjectModal.css';

interface ProjectModalProps {
  project: FlatProject;
  currentIndex: number;
  direction: number;
  transitionId: number;
  covered: boolean;
  imageOpen: boolean;
  moveSlide: (step: number) => void;
  setImageOpen: (open: boolean) => void;
  onCovered: () => void;
  onClose: () => void;
}

const NO_PREVIEWS: string[] = [];
const isVideo = (src: string) => /\.(mp4|webm|ogg)$/i.test(src);
const isYouTube = (src: string) => src.includes('youtube.com') || src.includes('youtu.be');

interface SlideImageProps {
  src: string;
  preview?: string;
  alt: string;
  covered: boolean;
  imageOpen: boolean;
  onImageOpenChange: (open: boolean) => void;
}

function SlideImage({ src, preview, alt, covered, imageOpen, onImageOpenChange }: SlideImageProps) {
  const trigger = useRef<HTMLButtonElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const decodeFailed = useRef(false);
  const [previewRatio, setPreviewRatio] = useState<number>();
  const [fullRatio, setFullRatio] = useState<number>();
  const ratio = fullRatio ?? previewRatio;
  const [origin, setOrigin] = useState<HTMLImageElement | null>(null);
  const isPresent = useIsPresent();

  useEffect(() => {
    let active = true;
    decodeFailed.current = false;
    const full = image.current!;
    full.decode().then(() => {
      if (active) setFullRatio(full.naturalWidth / full.naturalHeight);
    }).catch(() => {
      // Keep the gallery preview if the full image fails to decode.
      // For single-URL slides (e.g. external GIFs), reveal the element once loaded.
      if (!active) return;
      decodeFailed.current = true;
      if ((!preview || preview === src) && full.naturalWidth) {
        setFullRatio(full.naturalWidth / full.naturalHeight);
      }
    });
    return () => { active = false; };
  }, [src, preview]);

  useEffect(() => {
    if (!imageOpen || !isPresent || !covered || !ratio || origin) return;
    const visible = trigger.current?.querySelector<HTMLImageElement>('img:not([hidden])');
    if (visible?.naturalWidth) setOrigin(visible);
  }, [imageOpen, isPresent, covered, ratio, origin]);

  // Match THREE.TextureLoader's CORS mode to reuse the gallery's cached
  // image, then swap in the full-size element once it has decoded.
  return (
    <>
      <button
        ref={trigger}
        type="button"
        className="modal-image-trigger"
        style={{ '--ratio': ratio } as React.CSSProperties}
        aria-label={`Enlarge ${alt} image`}
        aria-haspopup="dialog"
        disabled={!isPresent || !ratio}
        onClick={event => {
          const visible = event.currentTarget.querySelector<HTMLImageElement>('img:not([hidden])');
          if (visible?.naturalWidth) {
            setOrigin(visible);
            onImageOpenChange(true);
          }
        }}
      >
        {!fullRatio && preview && preview !== src && (
          <img
            crossOrigin="anonymous"
            src={preview}
            alt={alt}
            className="modal-media-content"
            onLoad={({ currentTarget }) => setPreviewRatio(currentTarget.naturalWidth / currentTarget.naturalHeight)}
          />
        )}
        <img
          ref={image}
          hidden={!fullRatio}
          crossOrigin="anonymous"
          fetchPriority="high"
          src={src}
          alt={alt}
          className="modal-media-content"
          onLoad={({ currentTarget }) => {
            if (decodeFailed.current && (!preview || preview === src) && currentTarget.naturalWidth) {
              setFullRatio(currentTarget.naturalWidth / currentTarget.naturalHeight);
            }
          }}
        />
      </button>
      {origin && isPresent && (
        <ImageViewer
          open={imageOpen}
          origin={origin}
          src={fullRatio ? src : origin.src}
          alt={alt}
          onClose={userInitiated => {
            setOrigin(null);
            if (userInitiated) onImageOpenChange(false);
          }}
        />
      )}
    </>
  );
}

export const ProjectModal: React.FC<ProjectModalProps> = ({
  project, currentIndex, direction, transitionId, covered, imageOpen, moveSlide, setImageOpen, onCovered, onClose,
}) => {
  const previews = project.fullResPreviews ?? project.previews ?? NO_PREVIEWS;
  
  const reduceMotion = useReducedMotion();
  const enterDuration = reduceMotion ? 0 : 0.76;
  const exitDuration = reduceMotion ? 0 : 0.72;

  useEffect(() => {
    if (previews.length < 2) return;
    const neighbors = new Set([
      previews[(currentIndex + 1) % previews.length],
      previews[(currentIndex + previews.length - 1) % previews.length],
    ]);
    for (const src of neighbors) {
      if (isVideo(src) || isYouTube(src)) continue;
      const image = new Image();
      image.crossOrigin = 'anonymous';
      image.fetchPriority = 'low';
      image.src = src;
      // Speculative loads shouldn't interfere with the selected slide.
      image.decode().catch(() => {});
    }
  }, [currentIndex, previews]);

  // Close on Escape
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !document.fullscreenElement) onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  const currentMedia = previews[currentIndex];
  // Convert YouTube thumbnail previews back to embedded video URLs if needed.
  let youtubeVideoId = '';
  if (currentMedia && isYouTube(currentMedia)) {
    const match = currentMedia.match(/\/vi\/([a-zA-Z0-9_-]+)\//);
    if (match && match[1]) {
      youtubeVideoId = match[1];
    }
  }

  // The slide's own AnimatePresence doesn't see the outer dialog closing.
  const [isPresent, finishAudioExit] = usePresence(Boolean(youtubeVideoId));

  let currentSkills: string[] = [];
  if (project.skills && project.skills.length > 0) {
    if (Array.isArray(project.skills[0])) {
      currentSkills = (project.skills as string[][])[currentIndex] || [];
    } else {
      currentSkills = project.skills as string[];
    }
  }

  const isYouTubeLink = project.link?.includes('youtube.com') || project.link?.includes('youtu.be');
  const isGithubLink = project.link?.includes('github.com');

  const slideVariants = {
    enter: (direction: number) => ({
      x: `${-direction * 100}%`,
      opacity: 0,
      scale: 0.95
    }),
    center: {
      x: '0%',
      opacity: 1,
      scale: 1,
      zIndex: 2
    },
    exit: (direction: number) => ({
      x: `${direction * 100}%`,
      opacity: 0,
      scale: 0.95,
      zIndex: 0
    })
  };

  return (
    <div
      className="modal-overlay"
      inert={!isPresent}
      role="dialog"
      aria-labelledby="project-viewer-title"
      data-allow-touch
      onWheel={(event) => event.stopPropagation()}
    >
      <motion.div
        className="modal-sheet"
        initial={{ y: reduceMotion ? '0%' : '100%' }}
        animate="covered"
        exit="leaving"
        variants={{
          covered: { y: '0%', transition: { duration: enterDuration, ease: [0.65, 0, 0.2, 1] } },
          leaving: { y: reduceMotion ? '0%' : '-100%', transition: { duration: exitDuration, ease: [0.56, 0, 0.3, 1] } },
        }}
        onAnimationComplete={(variant) => {
          if (variant === 'covered') onCovered();
        }}
      >
        <motion.span
          aria-hidden="true"
          className="modal-sheet-edge leading"
          initial={{ scaleY: 0 }}
          animate={{
            // Hold the curve as it passes behind the top bar so the wings never retreat.
            scaleY: reduceMotion ? 0 : 1,
            transition: { duration: enterDuration * 0.46, ease: 'easeInOut' },
          }}
        />
        <motion.span
          aria-hidden="true"
          className="modal-sheet-edge trailing"
          initial={{ scaleY: 0 }}
          exit={{
            scaleY: reduceMotion ? 0 : [0, 1, 0],
            transition: { duration: exitDuration, times: [0, 0.58, 1], ease: 'easeInOut' },
          }}
        />
        <motion.div
          className="modal-container"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1, transition: { delay: reduceMotion ? 0 : 0.46, duration: reduceMotion ? 0 : 0.9 } }}
          exit={{ opacity: 0, transition: { duration: reduceMotion ? 0 : 0.18 } }}
        >
          <div className="modal-details">
            <div className="modal-details-scroll custom-scrollbar" data-allow-touch>
              <h2 className="modal-title" id="project-viewer-title">
                {project.name}
              </h2>
              <p className="modal-date">{project.date || "01.12.2026"}</p>

              <p className="modal-desc">
                {project.description.split(/(\[.*?\]\(.*?\))/g).map((part, i) => {
                  const match = part.match(/\[(.*?)\]\((.*?)\)/);
                  if (match) {
                    return <a key={i} href={match[2]} target="_blank" rel="noopener noreferrer" className="modal-desc-link">{match[1]}</a>;
                  }
                  return <React.Fragment key={i}>{part}</React.Fragment>;
                })}
              </p>

              {currentSkills.length > 0 && (
                <div>
                  <h3 className="modal-skills-title">Technologies & Tools</h3>
                  <div className="modal-skills-list">
                    {currentSkills.map((skill, idx) => (
                      <span
                        key={idx}
                        className="modal-skill-tag"
                      >
                        {skill}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {project.link && (
              <a
                href={project.link}
                target="_blank"
                rel="noopener noreferrer"
                className={`modal-external-btn ${isYouTubeLink ? 'youtube' : isGithubLink ? 'github' : ''}`}
                aria-label={isYouTubeLink ? 'Watch on YouTube' : isGithubLink ? 'View on GitHub' : 'Open project link'}
              >
                {isYouTubeLink ? (
                  <img src="/icons/youtube.svg" width={24} height={24} alt="YouTube" />
                ) : isGithubLink ? (
                  <img src="/icons/github.svg" width={24} height={24} alt="GitHub" />
                ) : (
                  <ExternalLink size={24} />
                )}
              </a>
            )}

            <button
              onClick={onClose}
              className="modal-close-btn"
              aria-label="Close project"
              autoFocus
            >
              <X size={24} />
            </button>
          </div>

          <div className={`modal-media${youtubeVideoId ? ' modal-youtube' : ''}${previews.length > 1 ? ' has-gallery' : ''}`} data-fit={project.previewFit}>
            {previews.length > 0 && (
              <AnimatePresence initial={false} custom={direction}>
                <motion.div
                  key={transitionId}
                  custom={direction}
                  variants={slideVariants}
                  initial="enter"
                  animate="center"
                  exit="exit"
                  transition={reduceMotion ? { duration: 0 } : {
                    x: { type: 'tween', duration: 0.4, ease: [0.22, 0.1, 0.22, 1] },
                    opacity: { duration: 0.2 },
                    scale: { duration: 0.3 }
                  }}
                  className="modal-media-inner"
                >
                  {youtubeVideoId ? (
                    <CustomYouTubePlayer
                      videoId={youtubeVideoId}
                      title={project.name}
                      poster={currentMedia}
                      finishAudioExit={finishAudioExit}
                    />
                  ) : isVideo(currentMedia) ? (
                    <video
                      src={currentMedia}
                      className="modal-media-content"
                      autoPlay
                      loop
                      muted
                      playsInline
                    />
                  ) : (
                    <SlideImage
                      src={currentMedia}
                      preview={project.previews?.[currentIndex]}
                      alt={project.name}
                      covered={covered}
                      imageOpen={imageOpen}
                      onImageOpenChange={setImageOpen}
                    />
                  )}
                </motion.div>
              </AnimatePresence>
            )}

            {/* Navigation Controls */}
            {previews.length > 1 && (
              <>
                <button
                  onClick={() => moveSlide(-1)}
                  aria-label="Previous preview"
                  data-tooltip="Previous"
                  className="modal-nav-btn modal-nav-prev"
                >
                  <ChevronLeft size={24} />
                </button>

                <button
                  onClick={() => moveSlide(1)}
                  aria-label="Next preview"
                  data-tooltip="Next"
                  className="modal-nav-btn modal-nav-next"
                >
                  <ChevronRight size={24} />
                </button>

                {/* Dots */}
                <div className="modal-dots">
                  {previews.map((_, idx) => (
                    <button
                      key={idx}
                      onClick={() => moveSlide(idx - currentIndex)}
                      aria-label={`Show preview ${idx + 1}`}
                      data-tooltip={`Preview ${idx + 1}`}
                      aria-current={idx === currentIndex}
                      className={`modal-dot ${idx === currentIndex ? 'active' : ''}`}
                    />
                  ))}
                </div>
              </>
            )}
          </div>
        </motion.div>
      </motion.div>
    </div>
  );
};
