import { useEffect, useRef } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import { useFBO } from '@react-three/drei';
import type { Object3D } from 'three';
import { useQuality } from '../hooks/useQuality';
import { transitionQuality } from './QualityManager';
import { globalGlassObjects, globalRefraction, globalRenderState } from './RenderState';

export const RefractionManager = () => {
  const { gl, size, viewport } = useThree();
  const { quality } = useQuality();
  const visibleGlass = useRef<Object3D[]>([]);
  const width = Math.floor(size.width * viewport.dpr);
  const height = Math.floor(size.height * viewport.dpr);
  const intro = useFBO(width, height);
  const refraction = useFBO(Math.ceil(width / 2), Math.ceil(height / 2));

  useEffect(() => {
    gl.initRenderTarget(refraction);
  }, [gl, refraction, width, height]);

  useFrame(({ scene, camera }) => {
    const { lens } = globalRenderState;
    const target = lens ? intro : refraction;
    globalRefraction.samples.value = transitionQuality[quality].glassSamples;
    globalRefraction.texture.value = target.texture;

    // During the overlap the lens and the glass share a single clean capture.
    // This keeps Three's transmission buffer at one size while the intro is visible.
    const visible = visibleGlass.current;
    visible.length = 0;
    for (const group of globalGlassObjects) {
      if (group.visible) {
        visible.push(group);
        group.visible = false;
      }
    }

    if (lens || visible.length) {
      gl.setRenderTarget(target);
      try {
        gl.render(scene, camera);
      } finally {
        gl.setRenderTarget(null);
        for (const group of visible) group.visible = true;
      }
    }

    if (!lens) {
      gl.render(scene, camera);
      return;
    }

    // The lens fills the screen. Only the foreground glass needs drawing over it.
    lens.material.uniforms.tDiffuse.value = intro.texture;
    lens.material.uniforms.resolution.value.set(width, height);
    const autoClear = gl.autoClear;
    lens.visible = true;
    try {
      gl.render(lens, camera);
      gl.autoClear = false;
      for (const group of visible) gl.render(group, camera);
    } finally {
      lens.visible = false;
      gl.autoClear = autoClear;
    }
  }, 1);

  return null;
};
