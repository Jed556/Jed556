import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { flushSync } from 'react-dom';
import { animate } from 'framer-motion';
import { YouTubeVideo } from '@videojs/react/media/youtube-video';
import type { YouTubeAdapter } from '@videojs/youtube-video';
import { ArrowLeft, LoaderCircle, Maximize, Pause, Play, Settings, Volume2, VolumeX } from 'lucide-react';
import './CustomYouTubePlayer.css';

interface CustomYouTubePlayerProps {
  videoId: string;
  title: string;
  poster: string;
  finishAudioExit?: (() => void) | null;
}

interface PlaybackSession {
  native: boolean;
  start: number;
  autoplay: boolean;
  muted: boolean;
}

function formatTime(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;
}

export function CustomYouTubePlayer({ videoId, title, poster, finishAudioExit }: CustomYouTubePlayerProps) {
  const media = useRef<YouTubeAdapter>(null);
  const [session, setSession] = useState<PlaybackSession | null>(null);
  const [playing, setPlaying] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState(false);
  const [muted, setMuted] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const watchUrl = `https://www.youtube.com/watch?v=${videoId}`;

  useEffect(() => {
    const player = media.current;
    if (!player) return;

    // YouTube reports its initial caption track as playback starts. Apply the
    // default only once per embed so a viewer's choice survives pauses and seeks.
    const disableDefaultCaptions = () => {
      for (const track of player.textTracks) {
        if (track.mode === 'showing') track.mode = 'disabled';
      }
    };
    player.addEventListener('playing', disableDefaultCaptions, { once: true });
    return () => player.removeEventListener('playing', disableDefaultCaptions);
  }, [session]);

  useEffect(() => {
    if (!finishAudioExit) return;
    const player = media.current;
    if (!player || player.paused || player.muted || !player.volume) {
      finishAudioExit();
      return;
    }

    const volume = player.volume;
    const fade = animate(volume, 0, {
      duration: 0.36,
      ease: 'easeOut',
      onUpdate: value => { player.volume = value; },
      onComplete: () => {
        player.pause();
        // Don't leave YouTube's saved volume at zero for the next video.
        player.volume = volume;
        finishAudioExit();
      },
    });
    return () => {
      fade.stop();
      if (player.target?.isConnected) player.volume = volume;
    };
  }, [finishAudioExit]);

  // YouTube reads controls only when the iframe loads. Resume in the new
  // frame and keep it mounted after fullscreen so its quality choice survives.
  function switchControls(native: boolean) {
    const player = media.current;
    if (!player) return;
    setSession({
      native,
      start: Math.floor(player.readyState ? player.currentTime : time),
      autoplay: playing,
      muted,
    });
    setWaiting(playing);
  }

  function fullscreen() {
    // Request fullscreen on the new, interactive iframe within the click gesture.
    flushSync(() => switchControls(true));
    void media.current?.requestFullscreen().catch(() => {
      // The native player stays usable inline if the browser denies fullscreen.
    });
  }

  function togglePlay() {
    const player = media.current;
    if (!player) return;
    if (playing) {
      player.pause();
      setPlaying(false);
      setWaiting(false);
    } else {
      void player.play();
    }
  }

  return (
    <div className="project-player">
      <div className="project-player-screen">
        {!session ? (
          <button
            className="project-player-poster"
            aria-label={`Play ${title}`}
            onClick={() => {
              setSession({ native: false, start: 0, autoplay: true, muted });
              setWaiting(true);
            }}
          >
            <img src={poster} alt="" />
            <span><Play size={28} fill="currentColor" /></span>
          </button>
        ) : error ? (
          <div className="project-player-error" role="alert">
            <p>This video couldn’t load.</p>
            <a href={watchUrl} target="_blank" rel="noopener noreferrer">Watch on YouTube</a>
          </div>
        ) : (
          <YouTubeVideo
            key={session.native ? 'native' : 'custom'}
            mediaRef={media}
            src={`${watchUrl}&t=${session.start}`}
            autoplay={session.autoplay}
            defaultMuted={session.muted}
            playsInline
            controls={session.native}
            onLoadedMetadata={() => setWaiting(false)}
            onDurationChange={({ currentTarget }) => setDuration(currentTarget.duration || 0)}
            onTimeUpdate={({ currentTarget }) => setTime(Math.floor(currentTarget.currentTime * 10) / 10)}
            onVolumeChange={({ currentTarget }) => setMuted(currentTarget.muted)}
            onPlay={() => setPlaying(true)}
            onWaiting={() => setWaiting(true)}
            onPlaying={() => { setPlaying(true); setWaiting(false); }}
            onPause={() => { setPlaying(false); setWaiting(false); }}
            onEnded={() => { setSession(null); setTime(0); setDuration(0); }}
            onError={() => setError(true)}
          />
        )}
      </div>

      {session && !error && (
        <div className="project-player-bar" role="group" aria-label="Playback controls">
          {session.native ? (
            <>
              <button onClick={() => switchControls(false)}><ArrowLeft size={16} /> Custom controls</button>
              <span className="project-player-hint">Settings → Quality</span>
            </>
          ) : (
            <>
              <button onClick={togglePlay} aria-label={playing ? 'Pause' : 'Play'}>
                {waiting ? <LoaderCircle className="project-player-spinner" /> :
                  playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
              </button>
              <span>{formatTime(time)}</span>
              <input
                type="range"
                aria-label="Seek"
                aria-valuetext={formatTime(time)}
                min={0}
                max={duration}
                step={0.1}
                disabled={!duration}
                value={time}
                style={{ '--played': `${duration ? time / duration * 100 : 0}%` } as CSSProperties}
                onChange={event => {
                  const value = event.currentTarget.valueAsNumber;
                  if (media.current) media.current.currentTime = value;
                  setTime(value);
                }}
              />
              <span>{formatTime(duration)}</span>
              <button
                aria-label={muted ? 'Unmute' : 'Mute'}
                onClick={() => { if (media.current) media.current.muted = !muted; }}
              >
                {muted ? <VolumeX /> : <Volume2 />}
              </button>
              <button
                aria-label="Show YouTube controls for video quality"
                data-tooltip="YouTube settings and quality"
                onClick={() => switchControls(true)}
              >
                <Settings /><span className="project-player-quality">Quality</span>
              </button>
              {document.fullscreenEnabled && (
                <button aria-label="Fullscreen" onClick={fullscreen}><Maximize /></button>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
