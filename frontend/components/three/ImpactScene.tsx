"use client";

import { useCallback, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

import type { ImpactNode, Report } from "@/lib/types";

import { DEPTH_COLORS, glow, type SceneHooks, type Stage, useStage } from "./useStage";

const COLUMN = 7;
const fileName = (path: string) => path.split("/").slice(-2).join("/");
const color = (node: ImpactNode) => DEPTH_COLORS[Math.min(node.depth, DEPTH_COLORS.length - 1)];
const heading = (depth: number) =>
  depth === 0 ? "Changed" : `${depth} step${depth > 1 ? "s" : ""} away`;

/** The impact graph in space: one plane of files per import step. Drag to turn it. */
export default function ImpactScene({
  impact,
  onUnsupported,
}: {
  impact: Report["impact"];
  onUnsupported: () => void;
}) {
  const [selected, setSelected] = useState<ImpactNode | null>(null);
  const labels = useRef<HTMLDivElement>(null);
  const zoom = useRef(1);
  const reset = useRef(() => {});

  const setup = useCallback(
    ({ scene, camera, renderer, element }: Stage): SceneHooks => {
      const world = new THREE.Group();
      scene.add(world);
      const columns: ImpactNode[][] = [];
      for (const node of impact.nodes) (columns[node.depth] ??= []).push(node);
      const middle = (columns.length - 1) / 2;

      const placed = new Map<string, { node: ImpactNode; group: THREE.Group }>();
      let tallest = 2;
      columns.forEach((column, depth) => {
        column.forEach((node, i) => {
          const spread = column.length > 12 ? 1.25 : 2.5;
          const radius = column.length === 1 ? 0 : spread * Math.sqrt(i + 0.6);
          tallest = Math.max(tallest, radius);
          const angle = i * 2.39996 + Math.PI / 2;
          const group = new THREE.Group();
          group.position.set(
            (depth - middle) * COLUMN,
            radius * Math.sin(angle),
            radius * Math.cos(angle),
          );
          const size = depth === 0 ? 0.85 : 0.55;
          const mesh = new THREE.Mesh(
            node.is_test
              ? new THREE.OctahedronGeometry(size * 1.2)
              : new THREE.SphereGeometry(size, 24, 24),
            new THREE.MeshBasicMaterial({
              color: node.is_test ? "#b9c0e8" : color(node),
              wireframe: node.is_test,
              transparent: true,
            }),
          );
          mesh.userData.path = node.path;
          group.add(mesh, glow(color(node), size * (depth === 0 ? 4.5 : 4), node.is_test ? 0.25 : 0.65));
          world.add(group);
          placed.set(node.path, { node, group });
        });
      });

      const links = impact.edges.flatMap(([from, to]) => {
        const a = placed.get(to); // the imported file
        const b = placed.get(from); // the file that depends on it
        if (!a || !b) return [];
        const outward = b.node.depth > a.node.depth;
        const line = new THREE.Line(
          new THREE.BufferGeometry().setFromPoints([a.group.position, b.group.position]),
          new THREE.LineBasicMaterial({ color: color(b.node), transparent: true }),
        );
        const pulse = outward ? glow(color(b.node), 0.8) : null;
        world.add(line, ...(pulse ? [pulse] : []));
        return [{ from, to, a: a.group.position, b: b.group.position, outward, line, pulse }];
      });

      // Labels are real text over the canvas, so they stay sharp and are set safely.
      const layer = labels.current!;
      layer.replaceChildren();
      const tag = (text: string, className: string) => {
        const span = document.createElement("span");
        span.textContent = text;
        span.className = `absolute -translate-x-1/2 whitespace-nowrap ${className}`;
        layer.append(span);
        return span;
      };
      const names = new Map(
        [...placed.values()].map(({ node }) => [
          node.path,
          tag(fileName(node.path), "rounded-md bg-black/70 px-1.5 py-0.5 font-mono text-[11px]"),
        ]),
      );
      const titles = columns.map((_, depth) =>
        tag(heading(depth), "text-xs font-medium uppercase tracking-wider text-muted"),
      );

      let hovered: string | null = null;
      let chosen: string | null = null;
      const related = () => {
        const focus = chosen ?? hovered;
        if (!focus) return null;
        const set = new Set([focus]);
        for (const { from, to } of links) {
          if (from === focus) set.add(to);
          if (to === focus) set.add(from);
        }
        return set;
      };

      const controls = new OrbitControls(camera, renderer.domElement);
      controls.enableZoom = false; // the page keeps scrolling normally
      controls.enablePan = false;
      controls.enableDamping = true;
      let touched = false;
      controls.addEventListener("start", () => (touched = true));

      const ray = new THREE.Raycaster();
      const meshes = [...placed.values()].map(({ group }) => group.children[0]);
      const pick = (event: PointerEvent) => {
        const box = renderer.domElement.getBoundingClientRect();
        ray.setFromCamera(
          new THREE.Vector2(
            ((event.clientX - box.left) / box.width) * 2 - 1,
            -((event.clientY - box.top) / box.height) * 2 + 1,
          ),
          camera,
        );
        return (ray.intersectObjects(meshes)[0]?.object.userData.path as string) ?? null;
      };
      let down = { x: 0, y: 0 };
      const onMove = (event: PointerEvent) => {
        hovered = pick(event);
        renderer.domElement.style.cursor = hovered ? "pointer" : "grab";
      };
      const onDown = (event: PointerEvent) => (down = { x: event.clientX, y: event.clientY });
      const onUp = (event: PointerEvent) => {
        if (Math.hypot(event.clientX - down.x, event.clientY - down.y) > 4) return; // a drag
        chosen = pick(event);
        setSelected(chosen ? placed.get(chosen)!.node : null);
      };
      renderer.domElement.addEventListener("pointermove", onMove);
      renderer.domElement.addEventListener("pointerdown", onDown);
      renderer.domElement.addEventListener("pointerup", onUp);

      let distance = 30;
      camera.position.set(-12, 9, 25);
      controls.saveState();
      reset.current = () => {
        controls.reset();
        zoom.current = 1;
        touched = false;
      };
      const spot = new THREE.Vector3();
      const place = (span: HTMLSpanElement, position: THREE.Vector3, lift: number) => {
        spot.copy(position).applyMatrix4(world.matrixWorld).project(camera);
        span.style.left = `${((spot.x + 1) / 2) * element.clientWidth}px`;
        span.style.top = `${((1 - spot.y) / 2) * element.clientHeight + lift}px`;
      };

      return {
        resize: (width, height) => {
          const slope = Math.tan((camera.fov * Math.PI) / 360);
          const halfWidth = middle * COLUMN + 3;
          distance = Math.max((tallest + 2.5) / slope, halfWidth / (slope * (width / height))) + 2;
        },
        frame: (time) => {
          if (!touched) world.rotation.y = Math.sin(time * 0.3) * 0.16 - 0.12;
          controls.update();
          camera.position.setLength(distance * zoom.current);
          world.updateMatrixWorld();
          const focus = related();
          for (const [path, { group }] of placed) {
            const dim = focus && !focus.has(path);
            ((group.children[0] as THREE.Mesh).material as THREE.Material).opacity = dim ? 0.2 : 1;
            group.children[1].visible = !dim;
            group.scale.setScalar(path === hovered || path === chosen ? 1.4 : 1);
          }
          for (const { from, to, a, b, outward, line, pulse } of links) {
            const lit = !focus || from === (chosen ?? hovered) || to === (chosen ?? hovered);
            (line.material as THREE.Material).opacity = lit ? (outward ? 0.5 : 0.18) : 0.05;
            if (pulse) {
              pulse.visible = lit && time > 0;
              pulse.position.lerpVectors(a, b, (time * 0.45 + Math.abs(a.y) * 0.13) % 1);
            }
          }
          for (const [path, span] of names) {
            const { node, group } = placed.get(path)!;
            const show = focus ? focus.has(path) : placed.size <= 14 || node.depth === 0;
            span.style.display = show ? "" : "none";
            if (show) place(span, group.position, 12);
          }
          titles.forEach((span, depth) =>
            place(span, new THREE.Vector3((depth - middle) * COLUMN, tallest + 1.6, 0), 0),
          );
        },
        dispose: () => {
          controls.dispose();
          layer.replaceChildren();
          renderer.domElement.removeEventListener("pointermove", onMove);
          renderer.domElement.removeEventListener("pointerdown", onDown);
          renderer.domElement.removeEventListener("pointerup", onUp);
        },
      };
    },
    [impact],
  );

  const ref = useStage(setup, onUnsupported);
  const step = (factor: number) => {
    zoom.current = Math.min(1.8, Math.max(0.5, zoom.current * factor));
  };

  return (
    <div>
      <div className="relative">
        <div
          ref={ref}
          role="img"
          aria-label="Files affected by this change, in three dimensions, by import distance"
          className="relative h-[460px] w-full overflow-hidden rounded-xl border border-line bg-[radial-gradient(ellipse_at_center,#161a36_0%,#080a14_70%)]"
        >
          <div ref={labels} className="pointer-events-none absolute inset-0 overflow-hidden" />
        </div>
        <div className="absolute right-3 bottom-3 flex gap-1">
          <button
            type="button"
            onClick={() => reset.current()}
            className="h-8 rounded-lg border border-line bg-black/60 px-3 text-xs hover:bg-white/10"
          >
            Reset view
          </button>
          {([["+", 0.85, "Zoom in"], ["−", 1.18, "Zoom out"]] as const).map(([text, factor, name]) => (
            <button
              key={name}
              type="button"
              aria-label={name}
              onClick={() => step(factor)}
              className="size-8 rounded-lg border border-line bg-black/60 text-lg leading-none hover:bg-white/10"
            >
              {text}
            </button>
          ))}
        </div>
      </div>
      <p aria-live="polite" className="mt-2 min-h-5 text-sm text-muted">
        {selected ? (
          <>
            <code className="font-mono text-foreground">{selected.path}</code>:{" "}
            {selected.depth === 0 ? "changed" : heading(selected.depth)}
            {selected.is_test && ", a test"}
            {selected.uses?.length ? `, uses ${selected.uses.join(", ")}` : ""}
          </>
        ) : (
          "Drag to turn. Click a file to trace its connections."
        )}
      </p>
    </div>
  );
}
