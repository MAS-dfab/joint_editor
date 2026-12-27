/**
 * How the view looks here: white, without the viewer's axes and grid, and without the flicker where two
 * beams share a face.
 *
 * Two faces in one plane are equally far from the camera, so which one is seen changes from pixel to pixel.
 * Each beam is drawn a hair behind the one before it, by colour, so the same one is always in front.
 * What is marked (the wood a processing takes) is in front of them all. Only the drawing moves, not the beams.
 *
 * A curved wall is made of many flat strips. Lines are drawn where faces meet at an angle, not between the strips.
 */
import type { PluginViewer } from "@compas-dev/compas-threejs-ts";
import { definePlugin } from "@compas-dev/compas-threejs-ts";
import * as THREE from "three";

const WHITE = new THREE.Color("#ffffff");
/** The last two groups of every beam mesh's guid (`BEAM_GUID_TAIL` in viewport.py). */
const BEAM_GUID_TAIL = "bea3-000000000000";

function meshes(object: THREE.Object3D): THREE.Mesh[] {
  const found: THREE.Mesh[] = [];
  object.traverse((child) => {
    if ((child as THREE.Mesh).isMesh) found.push(child as THREE.Mesh);
  });
  return found;
}

function colour(object: THREE.Object3D): number {
  const [mesh] = meshes(object);
  const material = mesh && ([mesh.material].flat()[0] as THREE.MeshStandardMaterial);
  return material?.color?.getHex() ?? 0;
}

function push(object: THREE.Object3D, back: number): void {
  for (const mesh of meshes(object)) {
    for (const material of [mesh.material].flat()) {
      // What is laid over the beams hides nothing behind it, so two sides in one plane don't take turns either.
      if (back < 0 && material.transparent && material.depthWrite) material.depthWrite = false;
      if (material.polygonOffset && material.polygonOffsetFactor === back) continue;
      material.polygonOffset = true;
      material.polygonOffsetFactor = back;
      material.polygonOffsetUnits = back * 4;
      material.needsUpdate = true;
    }
  }
}

/** Two faces closer to one plane than this (degrees) are one curved wall. */
const SMOOTH = 20;

function smooth(object: THREE.Object3D): void {
  object.traverse((child) => {
    const lines = child as THREE.LineSegments;
    const edges = lines.geometry as THREE.EdgesGeometry | undefined;
    if (!lines.isLineSegments || edges?.type !== "EdgesGeometry") return;
    const { geometry, thresholdAngle } = edges.parameters;
    if (!geometry || thresholdAngle === SMOOTH) return;
    lines.geometry = new THREE.EdgesGeometry(geometry, SMOOTH);
    edges.dispose();
  });
}

export const look = definePlugin({
  name: "look",
  setup(viewer: PluginViewer) {
    const { three } = viewer;
    // The plugin API gives out neither the scene nor a moment before it is drawn; an object in it has both (see section.ts).
    const hook = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial());
    hook.frustumCulled = false;
    const dress = (scene: THREE.Scene): void => {
      scene.background = WHITE;
      scene.traverse((child) => {
        if (child instanceof THREE.AxesHelper || child instanceof THREE.GridHelper || /Helper$/.test(child.type) && /Axes|Grid/.test(child.type)) child.visible = false;
      });
      const all = three.objects();
      const beams = all.filter(({ guid }) => guid.endsWith(BEAM_GUID_TAIL));
      // The first beam's colour is the lighter, yellow one: the highest number.
      for (const { object } of all) smooth(object);
      beams.sort((a, b) => colour(b.object) - colour(a.object)).forEach(({ object }, index) => push(object, index + 1));
      for (const { guid, object } of all) if (!guid.endsWith(BEAM_GUID_TAIL)) push(object, -1);
    };
    hook.onBeforeRender = (_renderer, scene) => dress(scene as THREE.Scene);
    const remove = three.addOverlay(hook);
    return () => {
      remove();
      hook.geometry.dispose();
      (hook.material as THREE.Material).dispose();
    };
  },
});
