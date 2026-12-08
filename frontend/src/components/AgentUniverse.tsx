"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Line, OrbitControls, Html } from "@react-three/drei";
import * as THREE from "three";
import { Eye, Layers, Sparkles } from "lucide-react";
import { AgentNode, MOCK_AGENTS } from "@/mock/data";

const TOOL_PLANETS = [
  { name: "ERP Payments", pos: [0, 0, 0] as [number, number, number], color: "#06b6d4", size: 1.5 },
  { name: "Payroll DB", pos: [10, 3, -6] as [number, number, number], color: "#f43f5e", size: 1.2 },
  { name: "Knowledge Base", pos: [-10, -2, -5] as [number, number, number], color: "#10b981", size: 1.3 },
  { name: "Vendor Email", pos: [6, -5, 8] as [number, number, number], color: "#f59e0b", size: 1.0 },
];

function InstancedAgentCloud({
  agents,
  onSelect,
}: {
  agents: AgentNode[];
  onSelect: (a: AgentNode, pos: [number, number, number]) => void;
}) {
  const meshRef = useRef<THREE.InstancedMesh>(null);
  const dummy = useMemo(() => new THREE.Object3D(), []);

  const positions = useMemo(() => {
    return agents.map((_, i) => {
      const angle = i * 0.42;
      const radius = 5 + (i % 18) * 0.9;
      const y = ((i % 11) - 5) * 1.1;
      return [Math.cos(angle) * radius, y, Math.sin(angle) * radius] as [number, number, number];
    });
  }, [agents]);

  useEffect(() => {
    const mesh = meshRef.current;
    if (!mesh) return;
    const color = new THREE.Color();
    agents.forEach((a, i) => {
      const [x, y, z] = positions[i];
      dummy.position.set(x, y, z);
      dummy.scale.setScalar(a.isSuspicious ? 1.45 : 0.9);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
      color.set(a.isSuspicious ? "#f43f5e" : a.framework === "LangGraph" ? "#6366f1" : "#06b6d4");
      mesh.setColorAt(i, color);
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  }, [agents, dummy, positions]);

  useFrame(({ clock }) => {
    const mesh = meshRef.current;
    if (!mesh) return;
    const t = clock.getElapsedTime();
    agents.forEach((a, i) => {
      if (!a.isSuspicious) return;
      const [x, y, z] = positions[i];
      const pulse = 1.3 + Math.sin(t * 4.5 + i) * 0.35;
      dummy.position.set(x, y, z);
      dummy.scale.setScalar(pulse);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
  });

  return (
    <instancedMesh
      ref={meshRef}
      args={[undefined, undefined, agents.length]}
      onClick={(e) => {
        e.stopPropagation();
        if (e.instanceId !== undefined && agents[e.instanceId]) {
          onSelect(agents[e.instanceId], positions[e.instanceId]);
        }
      }}
    >
      <sphereGeometry args={[0.24, 12, 12]} />
      <meshStandardMaterial toneMapped={false} roughness={0.25} metalness={0.3} />
    </instancedMesh>
  );
}

function CameraFlyController({ target }: { target: [number, number, number] | null }) {
  const { camera } = useThree();
  useFrame(() => {
    if (!target) return;
    const desired = new THREE.Vector3(target[0] + 4, target[1] + 2.5, target[2] + 5);
    camera.position.lerp(desired, 0.06);
  });
  return null;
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
        <Fallback2DUniverse agents={MOCK_AGENTS} onSelect={(a) => setSelected(a)} />
      ) : (
        <div className="h-[380px] w-full rounded-2xl overflow-hidden bg-[#060814] border border-border">
          <Canvas camera={{ position: [0, 8, 22], fov: 50 }} dpr={[1, 1.5]}>
            <ambientLight intensity={0.7} />
            <pointLight position={[10, 12, 10]} intensity={1.8} />

            {TOOL_PLANETS.map((p) => (
              <group key={p.name} position={p.pos}>
                <mesh>
                  <sphereGeometry args={[p.size, 24, 24]} />
                  <meshStandardMaterial color={p.color} emissive={p.color} emissiveIntensity={0.35} />
                </mesh>
                <Html distanceFactor={18} position={[0, p.size + 0.6, 0]}>
                  <span className="px-2 py-0.5 rounded bg-black/75 text-white text-[10px] font-semibold whitespace-nowrap">
                    {p.name}
                  </span>
                </Html>
                <Line
                  points={[[0, 0, 0], [-p.pos[0] * 0.7, -p.pos[1] * 0.7, -p.pos[2] * 0.7]]}
                  color={p.color}
                  lineWidth={1}
                  transparent
                  opacity={0.35}
                />
              </group>
            ))}

            <InstancedAgentCloud
              agents={MOCK_AGENTS}
              onSelect={(a, pos) => {
                setSelected(a);
                setFlyTarget(pos);
              }}
            />
            <CameraFlyController target={flyTarget} />
            <OrbitControls enableDamping dampingFactor={0.08} />
          </Canvas>
        </div>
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
