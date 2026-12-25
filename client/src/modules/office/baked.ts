// Shared loader for rooms baked in Blender (infra/blender/office_lib.py).
// Every mesh gets an unlit MeshBasicMaterial showing its baked texture: lighting is already painted in,
// so the GPU does no lighting maths. Each mesh gets its own material so hover can brighten just that one.
import { useFrame, useThree } from "@react-three/fiber";
import { type RefObject, useEffect, useMemo } from "react";
import {
  type Camera,
  type Group,
  type Mesh,
  MeshBasicMaterial,
  type MeshStandardMaterial,
  type Object3D,
  Vector3,
} from "three";

export function useBakedMeshes(scene: Group): Record<string, Mesh> {
  const gl = useThree((s) => s.gl);
  return useMemo(() => {
    const byName: Record<string, Mesh> = {};
    const maxAniso = gl.capabilities.getMaxAnisotropy();
    scene.traverse((o: Object3D) => {
      const m = o as Mesh;
      if (!m.isMesh) return;
      const src = m.material as MeshStandardMaterial;
      if (src.map) src.map.anisotropy = Math.min(8, maxAniso);
      m.material = new MeshBasicMaterial({ map: src.map, toneMapped: false });
      byName[m.name] = m;
    });
    return byName;
  }, [scene, gl]);
}

const STRAIGHT = 0.02; // closer to straight than about 1 degree
const direction = new Vector3();

/** The camera is on the right, or straight in front: then the left wall is not in the way and is shown. */
export const seesLeftWall = (camera: Camera) =>
  camera.getWorldDirection(direction).x < STRAIGHT;

/**
 * Dollhouse cut-away: hide the side wall that would stand between the camera and the room.
 * Decided every frame from where the camera actually is (not from React state), so walls can never
 * be out of step with the camera: once they were (window wall hidden at angle 2 in a user's browser).
 * Straight from the front both walls are seen from their end and hide nothing, so both stay.
 * extraLeft/extraRight: overlays that belong to those walls (window panes...).
 */
export function useCutaway(
  meshes: Record<string, Mesh>,
  leftOnly: string[],
  rightOnly: string[],
  extraLeft: RefObject<Object3D | null>[] = [],
  extraRight: RefObject<Object3D | null>[] = [],
) {
  useFrame(({ camera }) => {
    const left = seesLeftWall(camera);
    const right = camera.getWorldDirection(direction).x > -STRAIGHT;
    for (const n of leftOnly) if (meshes[n]) meshes[n].visible = left;
    for (const n of rightOnly) if (meshes[n]) meshes[n].visible = right;
    for (const r of extraLeft) if (r.current) r.current.visible = left;
    for (const r of extraRight) if (r.current) r.current.visible = right;
  });
}

/** Brighten the hovered object a little. */
export function useHoverTint(
  meshes: Record<string, Mesh>,
  idOf: (name: string) => string | undefined,
  hot: string | null,
) {
  useEffect(() => {
    for (const [name, m] of Object.entries(meshes)) {
      const id = idOf(name);
      (m.material as MeshBasicMaterial).color.setScalar(
        id && id === hot ? 1.12 : 1,
      );
    }
  }, [hot, meshes, idOf]);
}
