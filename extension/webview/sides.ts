/**
 * The names of the reference sides (RS1…RS6), written on the sides themselves: at the lower edge, next to the
 * corner every processing is measured from, along the side's own x-axis. They stay put when the view turns.
 *
 * The coloured patch over a side comes from Python, with the side's number at the end of its guid
 * (`_ref_side_guid` in viewport.py) and its corners in order from that corner. The name is a part of the patch, so
 * it goes where the patch goes, and with it.
 */
import type { PluginViewer } from "@compas-dev/compas-threejs-ts";
import { definePlugin } from "@compas-dev/compas-threejs-ts";
import * as THREE from "three";

const PATCH = /-51de0000000([1-6])$/;
/** In viewer units, metres. */
const HEIGHT = 0.022;
const PAST_AXES = 0.05;
const MARGIN = 0.004;

const textures = new Map<string, THREE.CanvasTexture>();

function written(text: string): THREE.CanvasTexture {
  const known = textures.get(text);
  if (known) return known;
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 128;
  const context = canvas.getContext("2d")!;
  context.font = '500 104px "Roboto Mono", monospace';
  context.textBaseline = "alphabetic";
  context.fillStyle = "#222222";
  context.fillText(text, 0, 104);
  const texture = new THREE.CanvasTexture(canvas);
  texture.anisotropy = 8;
  textures.set(text, texture);
  return texture;
}

/** The first three corners of the patch: from the side's origin along x, then along y. */
function corners(mesh: THREE.Mesh): THREE.Vector3[] {
  const { position } = mesh.geometry.attributes;
  const index = mesh.geometry.index;
  return [0, 1, 2].map((at) => new THREE.Vector3().fromBufferAttribute(position as THREE.BufferAttribute, index ? index.getX(at) : at));
}

function name(mesh: THREE.Mesh, side: string): void {
  const [origin, alongX, far] = corners(mesh);
  const x = alongX.clone().sub(origin);
  const y = far.clone().sub(alongX);
  const width = HEIGHT * 2;
  const from = x.length() > 2 * PAST_AXES + width ? PAST_AXES : (x.length() - width * 0.7) / 2;
  x.normalize();
  y.normalize();
  const label = new THREE.Mesh(
    new THREE.PlaneGeometry(width, HEIGHT),
    new THREE.MeshBasicMaterial({ map: written(`RS${side}`), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -16 }),
  );
  label.matrixAutoUpdate = false;
  label.matrix.makeBasis(x, y, x.clone().cross(y));
  label.matrix.setPosition(origin.addScaledVector(x, from + width / 2).addScaledVector(y, MARGIN + HEIGHT / 2));
  label.renderOrder = 5;
  label.raycast = () => {}; // a click goes to the beam
  mesh.add(label);
}

export const sides = definePlugin({
  name: "sides",
  setup(viewer: PluginViewer) {
    const done = new WeakSet<THREE.Object3D>();
    let frame = 0;
    const tick = (): void => {
      frame = requestAnimationFrame(tick);
      for (const { guid, object } of viewer.three.objects()) {
        const side = PATCH.exec(guid)?.[1];
        if (!side || done.has(object)) continue;
        done.add(object);
        const found: THREE.Mesh[] = [];
        object.traverse((child) => {
          if ((child as THREE.Mesh).isMesh) found.push(child as THREE.Mesh);
        });
        if (found[0]) name(found[0], side);
      }
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  },
});
