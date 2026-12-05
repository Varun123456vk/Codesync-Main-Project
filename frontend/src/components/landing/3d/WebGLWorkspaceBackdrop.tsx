import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';

interface WebGLWorkspaceBackdropProps {
  className?: string;
  nodeCount?: number;
  dark?: boolean;
}

function isWebGLSupported(): boolean {
  try {
    const canvas = document.createElement('canvas');
    return Boolean(
      window.WebGLRenderingContext &&
        (canvas.getContext('webgl') || canvas.getContext('experimental-webgl'))
    );
  } catch {
    return false;
  }
}

export const WebGLWorkspaceBackdrop: React.FC<WebGLWorkspaceBackdropProps> = ({
  className = '',
  nodeCount = 28,
  dark = false,
}) => {
  const hostRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || typeof window === 'undefined') return;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
    if (window.innerWidth < 768) return;
    if (!isWebGLSupported()) return;

    const width = host.clientWidth || 960;
    const height = host.clientHeight || 520;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    camera.position.set(0, 0.4, 11);

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'low-power' });
    } catch {
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    renderer.setSize(width, height);
    host.appendChild(renderer.domElement);

    const ambient = new THREE.AmbientLight(0xffffff, 0.75);
    const dirLight = new THREE.DirectionalLight(0x7ce3a0, 1.15);
    dirLight.position.set(5, 7, 8);
    scene.add(ambient, dirLight);

    // Instanced workspace nodes (lightweight single draw call)
    const count = Math.max(8, Math.min(nodeCount, 40));
    const boxGeo = new THREE.OctahedronGeometry(0.18, 0);
    const boxMat = new THREE.MeshStandardMaterial({
      color: dark ? 0x7ce3a0 : 0x4a7c59,
      roughness: 0.35,
      metalness: 0.2,
      transparent: true,
      opacity: dark ? 0.42 : 0.32,
    });
    const instanced = new THREE.InstancedMesh(boxGeo, boxMat, count);
    const dummy = new THREE.Object3D();
    const basePositions: Array<{ x: number; y: number; z: number; speed: number; phase: number }> = [];

    for (let i = 0; i < count; i++) {
      const angle = (i / count) * Math.PI * 2;
      const radius = 3.2 + (i % 4) * 1.15;
      const x = Math.cos(angle) * radius * 1.35;
      const y = Math.sin(angle * 1.5) * 1.9;
      const z = -1.5 - (i % 5) * 0.8;
      basePositions.push({ x, y, z, speed: 0.35 + (i % 5) * 0.08, phase: i * 0.65 });
      dummy.position.set(x, y, z);
      dummy.updateMatrix();
      instanced.setMatrixAt(i, dummy.matrix);
    }
    scene.add(instanced);

    // Subtle glowing connection ring
    const ringGeo = new THREE.TorusGeometry(4.4, 0.015, 8, 72);
    const ringMat = new THREE.MeshBasicMaterial({
      color: dark ? 0x7ce3a0 : 0x4a7c59,
      transparent: true,
      opacity: dark ? 0.18 : 0.14,
    });
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.rotation.x = Math.PI * 0.36;
    scene.add(ring);

    let mouseX = 0;
    let mouseY = 0;
    const onMouseMove = (e: MouseEvent) => {
      mouseX = (e.clientX / window.innerWidth - 0.5) * 0.9;
      mouseY = (e.clientY / window.innerHeight - 0.5) * 0.5;
    };
    window.addEventListener('mousemove', onMouseMove, { passive: true });

    let isVisible = true;
    const observer =
      typeof IntersectionObserver !== 'undefined'
        ? new IntersectionObserver(
            (entries) => {
              isVisible = Boolean(entries[0]?.isIntersecting);
            },
            { threshold: 0.05 }
          )
        : null;
    observer?.observe(host);

    const onResize = () => {
      if (!host) return;
      const w = host.clientWidth || 960;
      const h = host.clientHeight || 520;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener('resize', onResize);

    let rafId = 0;
    const start = performance.now();
    const animate = (now: number) => {
      rafId = requestAnimationFrame(animate);
      if (!isVisible) return;
      const t = (now - start) * 0.001;

      camera.position.x += (mouseX - camera.position.x) * 0.04;
      camera.position.y += (-mouseY + 0.4 - camera.position.y) * 0.04;
      camera.lookAt(0, 0, 0);

      ring.rotation.z = t * 0.06;
      for (let i = 0; i < count; i++) {
        const bp = basePositions[i];
        dummy.position.set(
          bp.x,
          bp.y + Math.sin(t * bp.speed + bp.phase) * 0.22,
          bp.z
        );
        dummy.rotation.set(t * 0.3 + bp.phase, t * 0.4 + bp.phase, 0);
        dummy.updateMatrix();
        instanced.setMatrixAt(i, dummy.matrix);
      }
      instanced.instanceMatrix.needsUpdate = true;
      renderer.render(scene, camera);
    };
    rafId = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(rafId);
      observer?.disconnect();
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('resize', onResize);
      boxGeo.dispose();
      boxMat.dispose();
      ringGeo.dispose();
      ringMat.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === host) {
        host.removeChild(renderer.domElement);
      }
    };
  }, [nodeCount, dark]);

  return (
    <div
      ref={hostRef}
      aria-hidden="true"
      className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`}
    />
  );
};

export default WebGLWorkspaceBackdrop;
