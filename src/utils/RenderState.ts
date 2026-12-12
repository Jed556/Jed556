import { Uniform, type BufferGeometry, type Mesh, type Object3D, type ShaderMaterial, type Texture } from 'three';

export type IntroLens = Mesh<BufferGeometry, ShaderMaterial>;
export const globalRenderState: { lens: IntroLens | null } = { lens: null };

export const globalGlassObjects = new Set<Object3D>();
export const globalRefraction = {
  texture: new Uniform<Texture | null>(null),
  samples: new Uniform<number>(16),
};
