"use client";

import React, { Component, ReactNode, useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { Eye, Layers, Sparkles } from "lucide-react";
import { AgentNode, MOCK_AGENTS } from "@/mock/data";

const TOOL_PLANETS = [
  { name: "ERP Payments", pos: [0, 0, 0] as [number, number, number], color: 0x06b6d4, size: 1.5 },
  { name: "Payroll DB", pos: [10, 3, -6] as [number, number, number], color: 0xf43f5e, size: 1.2 },
  { name: "Knowledge Base", pos: [-10, -2, -5] as [number, number, number], color: 0x10b981, size: 1.3 },
  { name: "Vendor Email", pos: [6, -5, 8] as [number, number, number], color: 0xf59e0b, size: 1.0 },
];

class WebGLErrorBoundary extends Component<
  { fallback: ReactNode; children: ReactNode },
  { hasError: boolean }
> {
  constructor(props: { fallback: ReactNode; children: ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) return this.props.fallback;
    return this.props.children;
  }
}

function ThreeUniverse({
  agents,
  onSelect,
  flyTarget,
  onWebGLFail,
}: {
  agents: AgentNode[];
  onSelect: (a: AgentNode, pos: [number, number, number]) => void;
  flyTarget: [number, number, number] | null;
  onWebGLFail: () => void;
}) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const flyRef = useRef<[number, number, number] | null>(flyTarget);
  flyRef.current = flyTarget;

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    } catch {
      onWebGLFail();
      return;
    }

    const width = container.clientWidth || 800;
    const height = container.clientHeight || 380;
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x060814);

    const camera = new THREE.PerspectiveCamera(50, width / height, 0.1, 200);
    camera.position.set(0, 8, 22);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;

    scene.add(new THREE.AmbientLight(0xffffff, 0.8));
    const point = new THREE.PointLight(0xffffff, 1.8);
    point.position.set(10, 12, 10);
    scene.add(point);

    // Tool planets & light-trail data flows
    TOOL_PLANETS.forEach((p) => {
      const geo = new THREE.SphereGeometry(p.size, 24, 24);
      const mat = new THREE.MeshStandardMaterial({
        color: p.color,
        emissive: p.color,
        emissiveIntensity: 0.35,
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(...p.pos);
      scene.add(mesh);

      const lineGeo = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(...p.pos),
        new THREE.Vector3(p.pos[0] * 0.3, p.pos[1] * 0.3, p.pos[2] * 0.3),
      ]);
      const lineMat = new THREE.LineBasicMaterial({ color: p.color, transparent: true, opacity: 0.35 });
      scene.add(new THREE.Line(lineGeo, lineMat));
    });

    // 500+ Instanced Agent Nodes
    const positions: [number, number, number][] = agents.map((_, i) => {
      const angle = i * 0.42;
      const radius = 5 + (i % 18) * 0.9;
      const y = ((i % 11) - 5) * 1.1;
      return [Math.cos(angle) * radius, y, Math.sin(angle) * radius];
    });

    const nodeGeo = new THREE.SphereGeometry(0.24, 12, 12);
    const nodeMat = new THREE.MeshStandardMaterial({ roughness: 0.25, metalness: 0.3 });
    const instanced = new THREE.InstancedMesh(nodeGeo, nodeMat, agents.length);
    const dummy = new THREE.Object3D();
    const color = new THREE.Color();

    agents.forEach((a, i) => {
      dummy.position.set(...positions[i]);
      dummy.scale.setScalar(a.isSuspicious ? 1.45 : 0.9);
      dummy.updateMatrix();
      instanced.setMatrixAt(i, dummy.matrix);
      color.set(a.isSuspicious ? 0xf43f5e : a.framework === "LangGraph" ? 0x6366f1 : 0x06b6d4);
      instanced.setColorAt(i, color);
    });
    instanced.instanceMatrix.needsUpdate = true;
    if (instanced.instanceColor) instanced.instanceColor.needsUpdate = true;
    scene.add(instanced);

    // Click-to-fly-in raycaster
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    const handleClick = (ev: MouseEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObject(instanced);
      if (hits.length > 0 && hits[0].instanceId !== undefined) {
        const idx = hits[0].instanceId;
        if (agents[idx]) {
          onSelect(agents[idx], positions[idx]);
        }
      }
    };
    renderer.domElement.addEventListener("click", handleClick);

    const handleResize = () => {
      if (!container) return;
      const w = container.clientWidth || 800;
      const h = container.clientHeight || 380;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", handleResize);

    let rafId = 0;
    const clock = new THREE.Clock();
    const animate = () => {
      rafId = requestAnimationFrame(animate);
      const t = clock.getElapsedTime();

      agents.forEach((a, i) => {
        if (!a.isSuspicious) return;
        dummy.position.set(...positions[i]);
        dummy.scale.setScalar(1.3 + Math.sin(t * 4.5 + i) * 0.35);
        dummy.updateMatrix();
        instanced.setMatrixAt(i, dummy.matrix);
      });
      instanced.instanceMatrix.needsUpdate = true;

      if (flyRef.current) {
        const [tx, ty, tz] = flyRef.current;
        camera.position.lerp(new THREE.Vector3(tx + 4, ty + 2.5, tz + 5), 0.06);
        controls.target.lerp(new THREE.Vector3(tx, ty, tz), 0.06);
      }

      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", handleResize);
      renderer.domElement.removeEventListener("click", handleClick);
      controls.dispose();
      nodeGeo.dispose();
      nodeMat.dispose();
      renderer.dispose();
    };
  }, [agents, onSelect, onWebGLFail]);

  return <div ref={mountRef} className="h-[380px] w-full rounded-2xl overflow-hidden bg-[#060814] border border-border" />;
}

function Fallback2DUniverse({
  agents,
  onSelect,
}: {
  agents: AgentNode[];
  onSelect: (a: AgentNode) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#060814";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    const cx = canvas.width / 2;
    const cy = canvas.height / 2;

    agents.forEach((a, i) => {
      const angle = i * 0.42;
      const r = 35 + (i % 20) * 8;
      const x = cx + Math.cos(angle) * r;
      const y = cy + Math.sin(angle) * (r * 0.55);
      ctx.beginPath();
      ctx.arc(x, y, a.isSuspicious ? 4.5 : 2.3, 0, Math.PI * 2);
      ctx.fillStyle = a.isSuspicious ? "#f43f5e" : a.framework === "LangGraph" ? "#6366f1" : "#06b6d4";
      ctx.fill();
    });
  }, [agents]);

  return (
    <div className="relative flex flex-col items-center justify-center bg-[#060814] rounded-2xl p-4">
      <canvas ref={canvasRef} width={720} height={340} className="w-full max-w-3xl h-[340px] rounded-xl" />
      <div className="mt-2 flex flex-wrap gap-2">
        {agents.filter((a) => a.isSuspicious).slice(0, 4).map((a) => (
          <button
            key={a.id}
            onClick={() => onSelect(a)}
            className="text-xs px-2.5 py-1 rounded-full bg-danger/20 border border-danger text-white"
          >
            Inspect {a.name}
          </button>
        ))}
      </div>
    </div>
  );
}

export default function AgentUniverse() {
  const [selected, setSelected] = useState<AgentNode | null>(null);
  const [flyTarget, setFlyTarget] = useState<[number, number, number] | null>(null);
  const [force2D, setForce2D] = useState(false);

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const lowCores = typeof navigator !== "undefined" && (navigator.hardwareConcurrency || 4) <= 2;
    if (reduced || lowCores) {
      setForce2D(true);
    }
  }, []);

  const fallback = <Fallback2DUniverse agents={MOCK_AGENTS} onSelect={(a) => setSelected(a)} />;

  return (
    <section
      aria-label="3D Agent Universe"
      className="rounded-3xl border border-border bg-surface p-6 shadow-xl"
    >
      <div className="flex flex-wrap items-center justify-between gap-4 mb-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-accent-2">
            <Sparkles className="w-4 h-4" aria-hidden="true" />
            Interactive Fleet Map (500 Agents)
          </span>
          <h3 className="text-xl md:text-2xl font-bold mt-1">Agent Universe</h3>
          <p className="text-xs text-muted mt-0.5">
            Click any glowing node to fly in. Red pulsing nodes indicate suspicious or quarantined agents.
          </p>
        </div>

        <button
          onClick={() => setForce2D((v) => !v)}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-border hover:bg-card text-xs font-semibold transition"
        >
          {force2D ? <Layers className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
          {force2D ? "Switch to 3D Universe" : "Switch to 2D Safe Mode"}
        </button>
      </div>

      {force2D ? (
        fallback
      ) : (
        <WebGLErrorBoundary fallback={fallback}>
          <ThreeUniverse
            agents={MOCK_AGENTS}
            flyTarget={flyTarget}
            onWebGLFail={() => setForce2D(true)}
            onSelect={(a, pos) => {
              setSelected(a);
              setFlyTarget(pos);
            }}
          />
        </WebGLErrorBoundary>
      )}

      {selected && (
        <div className="mt-4 rounded-2xl border border-border bg-card p-4 flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-base">{selected.name}</span>
              <span className="text-xs px-2 py-0.5 rounded-full bg-accent/20 text-accent font-semibold">
                {selected.framework}
              </span>
              <span
                className={`text-xs px-2 py-0.5 rounded-full font-semibold ${
                  selected.isSuspicious ? "bg-danger/20 text-danger" : "bg-success/20 text-success"
                }`}
              >
                {selected.status.toUpperCase()}
              </span>
            </div>
            <p className="text-xs text-muted mt-1">
              Department: {selected.department} | Tasks: {selected.tasksCompleted} | Avg Latency:{" "}
              {selected.latencyMs}ms | Risk Score: {selected.riskScore}
            </p>
          </div>
          <button
            onClick={() => {
              setSelected(null);
              setFlyTarget(null);
            }}
            className="text-xs px-3 py-1.5 rounded-lg border border-border hover:bg-surface"
          >
            Reset Camera
          </button>
        </div>
      )}
    </section>
  );
}
