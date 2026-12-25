import * as THREE from 'three';

export function isGif(src: string): boolean {
  return /\.gif(?:[?#]|$)/i.test(src);
}

export function normalizeGifDurationSeconds(durationMicroseconds: number | null | undefined): number {
  return durationMicroseconds && durationMicroseconds >= 20_000 ? durationMicroseconds / 1_000_000 : 0.1;
}

export interface AnimatedGifHandle {
  update: (dt: number) => void;
  dispose: () => void;
}

export interface LoadedGifTexture {
  texture: THREE.Texture;
  aspect: number;
  handle?: AnimatedGifHandle;
}

function configureTexture(texture: THREE.Texture): void {
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.generateMipmaps = false;
  texture.minFilter = THREE.LinearFilter;
  texture.magFilter = THREE.LinearFilter;
}

function createAbortError(): DOMException {
  return new DOMException('Aborted', 'AbortError');
}

export async function loadGifTexture(url: string, signal: AbortSignal): Promise<LoadedGifTexture> {
  const shouldDecodeAnimated =
    typeof window !== 'undefined' &&
    !window.matchMedia('(prefers-reduced-motion: reduce)').matches &&
    'ImageDecoder' in window &&
    (await ImageDecoder.isTypeSupported('image/gif').catch(() => false));

  if (shouldDecodeAnimated) {
    try {
      // mode: 'cors' with default credentials matches <img crossOrigin="anonymous">
      // so Section3 and ProjectModal share the browser HTTP cache.
      const response = await fetch(url, { mode: 'cors', signal });
      if (!response.ok) {
        throw new Error(`Failed to fetch GIF: ${response.status}`);
      }
      const buffer = await response.arrayBuffer();
      if (signal.aborted) {
        throw createAbortError();
      }

      const decoder = new ImageDecoder({ data: buffer, type: 'image/gif' });
      await decoder.tracks.ready;
      if (signal.aborted) {
        decoder.close();
        throw createAbortError();
      }

      const first = await decoder.decode({ frameIndex: 0 });
      if (signal.aborted) {
        first.image.close();
        decoder.close();
        throw createAbortError();
      }

      const srcW = first.image.displayWidth;
      const srcH = first.image.displayHeight;
      const scale = Math.min(1, 1024 / Math.max(srcW, srcH));
      const width = Math.max(1, Math.round(srcW * scale));
      const height = Math.max(1, Math.round(srcH * scale));

      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext('2d');
      if (!ctx) {
        first.image.close();
        decoder.close();
        throw new Error('2D canvas unavailable');
      }

      ctx.drawImage(first.image, 0, 0, width, height);
      let frameDuration = normalizeGifDurationSeconds(first.image.duration);
      first.image.close();

      const texture = new THREE.CanvasTexture(canvas);
      configureTexture(texture);
      texture.needsUpdate = true;

      const aspect = srcW / srcH;
      const frameCount = decoder.tracks.selectedTrack?.frameCount ?? 1;
      if (frameCount <= 1) {
        decoder.close();
        return { texture, aspect };
      }

      let disposed = false;
      let frameIndex = 0;
      let elapsed = 0;
      let decoding = false;

      const handle: AnimatedGifHandle = {
        update(dt: number) {
          if (disposed || decoding) return;
          elapsed += dt;
          if (elapsed < frameDuration) return;
          elapsed = Math.min(elapsed - frameDuration, frameDuration);
          const nextIndex = (frameIndex + 1) % frameCount;
          decoding = true;
          decoder
            .decode({ frameIndex: nextIndex })
            .then((result) => {
              decoding = false;
              if (disposed) {
                result.image.close();
                return;
              }
              ctx.clearRect(0, 0, width, height);
              ctx.drawImage(result.image, 0, 0, width, height);
              frameDuration = normalizeGifDurationSeconds(result.image.duration);
              result.image.close();
              frameIndex = nextIndex;
              texture.needsUpdate = true;
            })
            .catch(() => {
              decoding = false;
            });
        },
        dispose() {
          if (disposed) return;
          disposed = true;
          try {
            decoder.close();
          } catch {
            // Decoder may already be closed.
          }
          texture.dispose();
        },
      };

      return { texture, aspect, handle };
    } catch (err) {
      if (signal.aborted || (err instanceof DOMException && err.name === 'AbortError')) {
        throw createAbortError();
      }
      // Fall back to static first frame via TextureLoader.
    }
  }

  if (signal.aborted) {
    throw createAbortError();
  }

  // Use an isolated LoadingManager so late remote loads never re-trigger LoadingScreen.
  const fallbackLoader = new THREE.TextureLoader(new THREE.LoadingManager());
  const texture = await fallbackLoader.loadAsync(url);
  if (signal.aborted) {
    texture.dispose();
    throw createAbortError();
  }

  configureTexture(texture);
  const img = texture.image as { width?: number; height?: number } | undefined;
  const aspect = img?.width && img?.height ? img.width / img.height : 16 / 10;
  return { texture, aspect };
}
