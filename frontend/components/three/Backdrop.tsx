"use client";

import { useCallback } from "react";
import * as THREE from "three";

import { seeded, type SceneHooks, type Stage, useStage } from "./useStage";

/** A slow field of points behind every page. Decoration only. */
export default function Backdrop() {
  const setup = useCallback(({ scene, camera }: Stage): SceneHooks => {
    const random = seeded(11);
    const positions = new Float32Array(900 * 3);
    for (let i = 0; i < positions.length; i += 3) {
      positions[i] = (random() - 0.5) * 90;
      positions[i + 1] = (random() - 0.5) * 60;
      positions[i + 2] = (random() - 0.5) * 50;
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    const points = new THREE.Points(
      geometry,
      new THREE.PointsMaterial({ color: "#8d9bff", size: 0.11, transparent: true, opacity: 0.55 }),
    );
    scene.add(points);
    camera.position.z = 30;

    const pointer = { x: 0, y: 0 };
    const move = (event: PointerEvent) => {
      pointer.x = event.clientX / window.innerWidth - 0.5;
      pointer.y = event.clientY / window.innerHeight - 0.5;
    };
    window.addEventListener("pointermove", move);
    return {
      frame: (time) => {
        points.rotation.y = time * 0.012;
        camera.position.x += (pointer.x * 3 - camera.position.x) * 0.03;
        camera.position.y += (-pointer.y * 2 - camera.position.y) * 0.03;
        camera.lookAt(0, 0, 0);
      },
      dispose: () => window.removeEventListener("pointermove", move),
    };
  }, []);

  const ref = useStage(setup);
  return <div ref={ref} aria-hidden className="pointer-events-none fixed inset-0 -z-10" />;
}
