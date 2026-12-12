import React, { useEffect, useState } from 'react';
import type { FlatProject } from '../../../data/projects';
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion';
import { X, ChevronLeft, ChevronRight, ExternalLink } from 'lucide-react';
import { CustomYouTubePlayer } from './CustomYouTubePlayer';

import './ProjectModal.css';

interface ProjectModalProps {
  project: FlatProject;
  onCovered: () => void;
  onClose: () => void;
}

export const ProjectModal: React.FC<ProjectModalProps> = ({ project, onCovered, onClose }) => {
  const [currentIndex, setCurrentIndex] = useState(0);
  const [direction, setDirection] = useState(0);
  const previews = project.fullResPreviews || project.previews || [];
  
  const reduceMotion = useReducedMotion();
  const enterDuration = reduceMotion ? 0 : 0.76;
  const exitDuration = reduceMotion ? 0 : 0.72;

  // Close on Escape
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !document.fullscreenElement) onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  const nextSlide = () => {
    setDirection(1);
    setCurrentIndex((prev) => (prev + 1) % previews.length);
  };

  const prevSlide = () => {
    setDirection(-1);
    setCurrentIndex((prev) => (prev - 1 + previews.length) % previews.length);
  };

  const currentMedia = previews[currentIndex];
  const isVideo = currentMedia?.match(/\.(mp4|webm|ogg)$/i);
  const isYouTube = currentMedia?.includes('youtube.com') || currentMedia?.includes('youtu.be') || currentMedia?.includes('img.youtube.com');

  // Convert YouTube thumbnail previews back to embedded video URLs if needed.
  let youtubeVideoId = '';
  if (isYouTube) {
    const match = currentMedia.match(/\/vi\/([a-zA-Z0-9_-]+)\//);
    if (match && match[1]) {
      youtubeVideoId = match[1];
    }
  }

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
      x: direction > 0 ? 1000 : -1000,
      opacity: 0,
      scale: 0.95
    }),
    center: {
      x: 0,
      opacity: 1,
      scale: 1,
      zIndex: 2
    },
    exit: (direction: number) => ({
      x: direction < 0 ? 1000 : -1000,
      opacity: 0,
      scale: 0.95,
      zIndex: 0
    })
  };

  return (
    <div
      className="modal-overlay"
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
                title={isYouTubeLink ? 'Watch on YouTube' : isGithubLink ? 'View on GitHub' : 'Open Link'}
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

          <div className={`modal-media${youtubeVideoId ? ' modal-youtube' : ''}${previews.length > 1 ? ' has-gallery' : ''}`}>
            {previews.length > 0 && (
              <AnimatePresence initial={false} custom={direction}>
                <motion.div
                  key={currentIndex}
                  custom={direction}
                  variants={slideVariants}
                  initial="enter"
                  animate="center"
                  exit="exit"
                  transition={reduceMotion ? { duration: 0 } : {
                    x: { type: "spring", stiffness: 300, damping: 30 },
                    opacity: { duration: 0.2 },
                    scale: { duration: 0.3 }
                  }}
                  className="modal-media-inner"
                >
                  {youtubeVideoId ? (
                    <CustomYouTubePlayer videoId={youtubeVideoId} title={project.name} poster={currentMedia} />
                  ) : isVideo ? (
                    <video
                      src={currentMedia}
                      className="modal-media-content"
                      autoPlay
                      loop
                      muted
                      playsInline
                    />
                  ) : (
                    <img
                      src={currentMedia}
                      alt={project.name}
                      className="modal-media-content"
                    />
                  )}
                </motion.div>
              </AnimatePresence>
            )}

            {/* Navigation Controls */}
            {previews.length > 1 && (
              <>
                <button
                  onClick={prevSlide}
                  aria-label="Previous preview"
                  className="modal-nav-btn modal-nav-prev"
                >
                  <ChevronLeft size={24} />
                </button>

                <button
                  onClick={nextSlide}
                  aria-label="Next preview"
                  className="modal-nav-btn modal-nav-next"
                >
                  <ChevronRight size={24} />
                </button>

                {/* Dots */}
                <div className="modal-dots">
                  {previews.map((_, idx) => (
                    <button
                      key={idx}
                      onClick={() => setCurrentIndex(idx)}
                      aria-label={`Show preview ${idx + 1}`}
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
