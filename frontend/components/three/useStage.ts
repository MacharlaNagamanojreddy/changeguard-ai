"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

export type Stage = {
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  renderer: THREE.WebGLRenderer;
  element: HTMLDivElement;
  /** The user asked for reduced motion: time stays at 0, interaction still renders. */
  still: boolean;
};
export type SceneHooks = {
  frame?: (time: number) => void;
  resize?: (width: number, height: number) => void;
  dispose?: () => void;
};

/** Own a WebGL canvas inside a div: sizing, animation, pausing off screen and cleanup. */
export function useStage(setup: (stage: Stage) => SceneHooks, onUnsupported?: () => void) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      if (onUnsupported) queueMicrotask(onUnsupported);
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
    renderer.domElement.style.display = "block";
    element.prepend(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 400);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const hooks = setup({ scene, camera, renderer, element, still });

    const resize = () => {
      const { clientWidth: width, clientHeight: height } = element;
      if (!width || !height) return;
      renderer.setSize(width, height);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
      hooks.resize?.(width, height);
    };
    resize();
    const sizes = new ResizeObserver(resize);
    sizes.observe(element);

    let visible = true;
    const watcher = new IntersectionObserver(([entry]) => (visible = entry.isIntersecting));
    watcher.observe(element);

    let request = 0;
    const started = performance.now();
    const loop = (now: number) => {
      request = requestAnimationFrame(loop);
      if (!visible) return;
      hooks.frame?.(still ? 0 : (now - started) / 1000);
      renderer.render(scene, camera);
    };
    request = requestAnimationFrame(loop);

    return () => {
      cancelAnimationFrame(request);
      sizes.disconnect();
      watcher.disconnect();
      hooks.dispose?.();
      scene.traverse((object) => {
        const item = object as THREE.Mesh;
        item.geometry?.dispose();
        for (const material of [item.material].flat().filter(Boolean)) {
          (material as THREE.SpriteMaterial).map?.dispose();
          material.dispose();
        }
      });
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
    };
  }, [setup, onUnsupported]);

  return ref;
}

/** Small deterministic random generator, so a scene looks the same on every visit. */
export function seeded(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function glow(color: string, size: number, opacity = 0.9) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 128;
  const context = canvas.getContext("2d")!;
  const gradient = context.createRadialGradient(64, 64, 0, 64, 64, 64);
  gradient.addColorStop(0, "rgba(255,255,255,1)");
  gradient.addColorStop(0.25, "rgba(255,255,255,0.45)");
  gradient.addColorStop(1, "rgba(255,255,255,0)");
  context.fillStyle = gradient;
  context.fillRect(0, 0, 128, 128);
  const sprite = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: new THREE.CanvasTexture(canvas),
      color,
      opacity,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  );
  sprite.scale.setScalar(size);
  return sprite;
}

export const DEPTH_COLORS = ["#ff7a59", "#8b6cff", "#4f8cff", "#22d3ee"];
