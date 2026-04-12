import React, { useEffect, useRef, useCallback } from "react";
import type { JarisState } from "../hooks/useJarisSocket";
import { AiLoader } from "./AiLoader";

/* ── colour palette ─────────────────────────────────── */
const COLORS = ["#4fc3f7", "#80d8ff", "#4fc3f7", "#80d8ff", "#ffffff"];

function pickColor(): string {
  return COLORS[Math.floor(Math.random() * COLORS.length)];
}

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/* ── lerp helpers ───────────────────────────────────── */
function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

/* ── particle type ──────────────────────────────────── */
interface Particle {
  x: number;
  y: number;
  prevX: number;
  prevY: number;
  vx: number;
  vy: number;
  size: number;
  baseSize: number;
  opacity: number;
  baseOpacity: number;
  color: string;
  rgb: [number, number, number];
  angle: number; // for orbit
  orbitRadius: number;
  orbitSpeed: number;
  flickerPhase: number;
  life: number; // 0-1 used for wave timing in speaking
}

const PARTICLE_COUNT = 200;

/* ── state config ───────────────────────────────────── */
interface StateConfig {
  centerGravity: number; // 0 = none, 1 = strong pull to center
  velocityScale: number;
  sizeMultiplier: number;
  opacityMultiplier: number;
  orbitStrength: number; // 0 = no orbit, 1 = full orbit
  burstStrength: number; // speaking outward burst
  drawTrails: boolean;
  glowSize: number;
}

const STATE_CONFIGS: Record<JarisState, StateConfig> = {
  idle: {
    centerGravity: 0.0,
    velocityScale: 0.3,
    sizeMultiplier: 1.2,
    opacityMultiplier: 0.8,
    orbitStrength: 0.0,
    burstStrength: 0.0,
    drawTrails: false,
    glowSize: 15,
  },
  listening: {
    centerGravity: 0.6,
    velocityScale: 0.5,
    sizeMultiplier: 1.5,
    opacityMultiplier: 1.0,
    orbitStrength: 0.0,
    burstStrength: 0.0,
    drawTrails: false,
    glowSize: 18,
  },
  processing: {
    centerGravity: 0.3,
    velocityScale: 1.5,
    sizeMultiplier: 1.3,
    opacityMultiplier: 1.0,
    orbitStrength: 1.0,
    burstStrength: 0.0,
    drawTrails: false,
    glowSize: 20,
  },
  speaking: {
    centerGravity: 0.1,
    velocityScale: 1.0,
    sizeMultiplier: 1.4,
    opacityMultiplier: 1.0,
    orbitStrength: 0.0,
    burstStrength: 1.0,
    drawTrails: true,
    glowSize: 20,
  },
};

/* ── component ──────────────────────────────────────── */
interface JarvisParticlesProps {
  state: JarisState;
  className?: string;
}

export default function JarvisParticles({ state, className }: JarvisParticlesProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const particlesRef = useRef<Particle[]>([]);
  const animRef = useRef<number>(0);
  const configRef = useRef<StateConfig>({ ...STATE_CONFIGS.idle });
  const targetConfigRef = useRef<StateConfig>({ ...STATE_CONFIGS.idle });
  const timeRef = useRef<number>(0);
  const burstTimerRef = useRef<number>(0);
  const sizeRef = useRef<{ w: number; h: number }>({ w: 450, h: 450 });

  // Update target config when state changes
  useEffect(() => {
    targetConfigRef.current = STATE_CONFIGS[state];
    // Trigger a burst wave when entering speaking
    if (state === "speaking") {
      burstTimerRef.current = 0;
    }
  }, [state]);

  // Initialize particles
  const initParticles = useCallback((w: number, h: number) => {
    const cx = w / 2;
    const cy = h / 2;
    const particles: Particle[] = [];

    for (let i = 0; i < PARTICLE_COUNT; i++) {
      const angle = Math.random() * Math.PI * 2;
      const radius = Math.random() * Math.min(w, h) * 0.35;
      const x = cx + Math.cos(angle) * radius;
      const y = cy + Math.sin(angle) * radius;
      const color = pickColor();
      const baseSize = 2 + Math.random() * 4;
      const baseOpacity = 0.6 + Math.random() * 0.3;

      particles.push({
        x,
        y,
        prevX: x,
        prevY: y,
        vx: (Math.random() - 0.5) * 0.5,
        vy: (Math.random() - 0.5) * 0.5,
        size: baseSize,
        baseSize,
        opacity: baseOpacity,
        baseOpacity,
        color,
        rgb: hexToRgb(color),
        angle: angle,
        orbitRadius: 30 + Math.random() * 100,
        orbitSpeed: 0.5 + Math.random() * 1.5,
        flickerPhase: Math.random() * Math.PI * 2,
        life: Math.random(),
      });
    }
    particlesRef.current = particles;
  }, []);

  // Resize handler + init
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const resize = () => {
      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      const w = rect.width * dpr;
      const h = rect.height * dpr;
      canvas.width = w;
      canvas.height = h;
      sizeRef.current = { w, h };

      if (particlesRef.current.length === 0) {
        initParticles(w, h);
      }
    };

    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    resize();

    return () => observer.disconnect();
  }, [initParticles]);

  // Main animation loop
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const animate = () => {
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        animRef.current = requestAnimationFrame(animate);
        return;
      }

      const { w, h } = sizeRef.current;
      const cx = w / 2;
      const cy = h / 2;
      const dt = 1 / 60;
      timeRef.current += dt;
      const t = timeRef.current;

      // Lerp current config toward target
      const cur = configRef.current;
      const tgt = targetConfigRef.current;
      const lerpRate = 0.04;

      cur.centerGravity = lerp(cur.centerGravity, tgt.centerGravity, lerpRate);
      cur.velocityScale = lerp(cur.velocityScale, tgt.velocityScale, lerpRate);
      cur.sizeMultiplier = lerp(cur.sizeMultiplier, tgt.sizeMultiplier, lerpRate);
      cur.opacityMultiplier = lerp(cur.opacityMultiplier, tgt.opacityMultiplier, lerpRate);
      cur.orbitStrength = lerp(cur.orbitStrength, tgt.orbitStrength, lerpRate);
      cur.burstStrength = lerp(cur.burstStrength, tgt.burstStrength, lerpRate);
      cur.drawTrails = tgt.drawTrails;
      cur.glowSize = lerp(cur.glowSize, tgt.glowSize, lerpRate);

      // Clear canvas (transparent)
      ctx.clearRect(0, 0, w, h);

      // Subtle center background glow
      const centerGlow = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.min(w, h) * 0.35);
      centerGlow.addColorStop(0, "rgba(79, 195, 247, 0.08)");
      centerGlow.addColorStop(1, "transparent");
      ctx.fillStyle = centerGlow;
      ctx.fillRect(0, 0, w, h);

      // Update burst timer for speaking waves
      burstTimerRef.current += dt;

      const particles = particlesRef.current;

      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];

        // Save previous position for trails
        p.prevX = p.x;
        p.prevY = p.y;

        // Vector from particle to center
        const dx = cx - p.x;
        const dy = cy - p.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const nx = dx / dist;
        const ny = dy / dist;

        // ── Gravity toward center ──
        if (cur.centerGravity > 0.01) {
          const gravForce = cur.centerGravity * 0.8;
          p.vx += nx * gravForce;
          p.vy += ny * gravForce;
        }

        // ── Orbit around center ──
        if (cur.orbitStrength > 0.01) {
          p.angle += p.orbitSpeed * dt * 3 * cur.orbitStrength;
          const targetX = cx + Math.cos(p.angle) * p.orbitRadius;
          const targetY = cy + Math.sin(p.angle) * p.orbitRadius;
          p.vx += (targetX - p.x) * 0.05 * cur.orbitStrength;
          p.vy += (targetY - p.y) * 0.05 * cur.orbitStrength;
        }

        // ── Speaking burst waves ──
        if (cur.burstStrength > 0.01) {
          // Create periodic outward waves
          const wavePhase = (burstTimerRef.current * 2 + p.life * 3) % 3;
          if (wavePhase < 1.0) {
            // Outward push
            const burstForce = cur.burstStrength * 2.0 * (1 - wavePhase);
            p.vx -= nx * burstForce;
            p.vy -= ny * burstForce;
          } else {
            // Gentle return
            p.vx += nx * cur.burstStrength * 0.3;
            p.vy += ny * cur.burstStrength * 0.3;
          }
        }

        // ── Random drift (idle wandering) ──
        p.vx += (Math.random() - 0.5) * 0.15 * cur.velocityScale;
        p.vy += (Math.random() - 0.5) * 0.15 * cur.velocityScale;

        // ── Damping ──
        p.vx *= 0.96;
        p.vy *= 0.96;

        // ── Move ──
        p.x += p.vx * cur.velocityScale;
        p.y += p.vy * cur.velocityScale;

        // ── Soft boundary (push back if too far) ──
        const maxDist = Math.min(w, h) * 0.45;
        const edgeDist = Math.sqrt((p.x - cx) ** 2 + (p.y - cy) ** 2);
        if (edgeDist > maxDist) {
          const pushBack = (edgeDist - maxDist) * 0.05;
          const edgeNx = (cx - p.x) / edgeDist;
          const edgeNy = (cy - p.y) / edgeDist;
          p.vx += edgeNx * pushBack;
          p.vy += edgeNy * pushBack;
        }

        // ── Size and opacity ──
        p.size = p.baseSize * cur.sizeMultiplier;
        p.opacity = p.baseOpacity * cur.opacityMultiplier;

        // Sparkle flicker for processing
        if (cur.orbitStrength > 0.3) {
          const flicker = Math.sin(t * 8 + p.flickerPhase) * 0.5 + 0.5;
          p.opacity *= 0.5 + flicker * 0.5;
          p.size *= 0.8 + flicker * 0.4;
        }

        // Listening pulse
        if (cur.centerGravity > 0.3) {
          const pulse = Math.sin(t * 2) * 0.15 + 1;
          p.size *= pulse;
          p.opacity *= 0.85 + Math.sin(t * 2 + i * 0.1) * 0.15;
        }

        // ── Draw trail (speaking) ──
        if (cur.drawTrails && cur.burstStrength > 0.2) {
          const trailDx = p.x - p.prevX;
          const trailDy = p.y - p.prevY;
          const trailLen = Math.sqrt(trailDx * trailDx + trailDy * trailDy);
          if (trailLen > 1) {
            ctx.beginPath();
            ctx.moveTo(p.prevX, p.prevY);
            ctx.lineTo(p.x, p.y);
            ctx.strokeStyle = `rgba(${p.rgb[0]}, ${p.rgb[1]}, ${p.rgb[2]}, ${p.opacity * 0.3})`;
            ctx.lineWidth = p.size * 0.5;
            ctx.stroke();
          }
        }

        // ── Draw particle with glow ──
        ctx.save();
        ctx.shadowColor = `rgba(${p.rgb[0]}, ${p.rgb[1]}, ${p.rgb[2]}, ${p.opacity * 0.6})`;
        ctx.shadowBlur = cur.glowSize;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${p.rgb[0]}, ${p.rgb[1]}, ${p.rgb[2]}, ${p.opacity})`;
        ctx.fill();
        ctx.restore();

        // ── Bright core for white sparkle highlights ──
        if (p.color === "#ffffff" || Math.random() < 0.02) {
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.size * 0.3, 0, Math.PI * 2);
          ctx.fillStyle = `rgba(255, 255, 255, ${p.opacity * 0.8})`;
          ctx.fill();
        }
      }

      animRef.current = requestAnimationFrame(animate);
    };

    animRef.current = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(animRef.current);
  }, []);

  return (
    <div className={`relative w-full h-full ${className || ""}`}>
      {/* Canvas fills the container */}
      <canvas
        ref={canvasRef}
        className="w-full h-full"
        style={{ display: "block" }}
      />

      {/* Processing overlay — AiLoader */}
      {state === "processing" && (
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
          <AiLoader size={120} text="Processing" />
        </div>
      )}
    </div>
  );
}
