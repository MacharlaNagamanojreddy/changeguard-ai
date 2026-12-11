"use client";

import { useCallback } from "react";
import * as THREE from "three";

import { DEPTH_COLORS, glow, seeded, type SceneHooks, type Stage, useStage } from "./useStage";

const RINGS = [
  { count: 7, radius: 3.4 },
  { count: 13, radius: 6 },
  { count: 21, radius: 8.6 },
];

/** A change at the centre, and its effect travelling outward through what depends on it. */
export default function HeroScene() {
  const setup = useCallback(({ scene, camera, element }: Stage): SceneHooks => {
    const random = seeded(7);
    const world = new THREE.Group();
    scene.add(world);

    const dot = (position: THREE.Vector3, color: string, size: number) => {
      const node = new THREE.Group();
      node.position.copy(position);
      node.add(
        new THREE.Mesh(
          new THREE.SphereGeometry(size, 20, 20),
          new THREE.MeshBasicMaterial({ color }),
        ),
        glow(color, size * 7, 0.7),
      );
      world.add(node);
      return node;
    };

    const centre = dot(new THREE.Vector3(), DEPTH_COLORS[0], 0.55);
    const shells = [1.2, 1.7].map((radius, index) => {
      const shell = new THREE.Mesh(
        new THREE.IcosahedronGeometry(radius, 1),
        new THREE.MeshBasicMaterial({
          color: DEPTH_COLORS[0],
          wireframe: true,
          transparent: true,
          opacity: index ? 0.12 : 0.3,
        }),
      );
      world.add(shell);
      return shell;
    });

    type Link = { from: THREE.Vector3; to: THREE.Vector3; ring: number; pulse: THREE.Sprite };
    const links: Link[] = [];
    const nodes: { object: THREE.Group; ring: number }[] = [];
    let previous = [centre.position];
    RINGS.forEach(({ count, radius }, ring) => {
      const placed: THREE.Vector3[] = [];
      for (let i = 0; i < count; i++) {
        // Points spread evenly over a flattened sphere, then nudged.
        const y = 1 - (2 * (i + 0.5)) / count;
        const around = i * 2.39996 + ring;
        const flat = Math.sqrt(1 - y * y);
        const position = new THREE.Vector3(Math.cos(around) * flat, y * 0.65, Math.sin(around) * flat)
          .multiplyScalar(radius + (random() - 0.5));
        placed.push(position);
        const color = DEPTH_COLORS[ring + 1];
        nodes.push({ object: dot(position, color, 0.24 - ring * 0.04), ring });

        const parent = previous.reduce((best, p) =>
          p.distanceTo(position) < best.distanceTo(position) ? p : best,
        );
        const line = new THREE.Line(
          new THREE.BufferGeometry().setFromPoints([parent, position]),
          new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.3 }),
        );
        const pulse = glow(color, 0.9);
        world.add(line, pulse);
        links.push({ from: parent, to: position, ring, pulse });
      }
      previous = placed;
    });

    const pointer = { x: 0, y: 0 };
    const move = (event: PointerEvent) => {
      pointer.x = event.clientX / window.innerWidth - 0.5;
      pointer.y = event.clientY / window.innerHeight - 0.5;
    };
    window.addEventListener("pointermove", move);

    return {
      resize: (width, height) => {
        const wide = width / height > 1.25;
        world.position.set(wide ? 6 : 0, wide ? 0 : 4, 0);
        camera.position.set(0, 0, wide ? 24 : 34);
        element.style.opacity = wide ? "1" : "0.55";
      },
      frame: (time) => {
        world.rotation.y += (time * 0.09 + pointer.x * 0.7 - world.rotation.y) * 0.05;
        world.rotation.x += (0.22 + pointer.y * 0.35 - world.rotation.x) * 0.05;
        shells[0].rotation.set(time * 0.5, time * 0.35, 0);
        shells[1].rotation.set(-time * 0.2, time * 0.15, 0);
        // The wave: ring 0 lights during the first second, ring 1 the next, and so on.
        const wave = (time * 0.8) % 4.2;
        for (const { from, to, ring, pulse } of links) {
          const progress = wave - ring;
          pulse.visible = progress >= 0 && progress <= 1;
          if (pulse.visible) pulse.position.lerpVectors(from, to, progress);
        }
        for (const { object, ring } of nodes) {
          const since = wave - ring - 1;
          object.scale.setScalar(since >= 0 && since < 0.6 ? 1.8 - since * 1.33 : 1);
        }
      },
      dispose: () => window.removeEventListener("pointermove", move),
    };
  }, []);

  const ref = useStage(setup);
  return <div ref={ref} aria-hidden className="absolute inset-0" />;
}
