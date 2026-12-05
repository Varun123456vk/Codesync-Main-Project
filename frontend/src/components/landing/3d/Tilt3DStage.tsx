import React, { useEffect, useRef, useState } from 'react';

interface Tilt3DStageProps {
  children: React.ReactNode;
  className?: string;
  maxTiltDeg?: number;
  baseRotateX?: number;
}

export const Tilt3DStage: React.FC<Tilt3DStageProps> = ({
  children,
  className = '',
  maxTiltDeg = 4,
  baseRotateX = 1.5,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [tilt, setTilt] = useState({ rx: baseRotateX, ry: 0, gx: 50, gy: 50, active: false });
  const [motionAllowed, setMotionAllowed] = useState(true);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    const check = () => {
      const narrow = window.innerWidth < 768;
      setMotionAllowed(!mq?.matches && !narrow);
    };
    check();
    mq?.addEventListener?.('change', check);
    window.addEventListener('resize', check);
    return () => {
      mq?.removeEventListener?.('change', check);
      window.removeEventListener('resize', check);
    };
  }, []);

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!motionAllowed || !containerRef.current) return;
    const rect = containerRef.current.getBoundingClientRect();
    const px = (e.clientX - rect.left) / rect.width;
    const py = (e.clientY - rect.top) / rect.height;
    const ry = (px - 0.5) * maxTiltDeg * 2;
    const rx = baseRotateX + (0.5 - py) * maxTiltDeg * 1.4;
    setTilt({ rx, ry, gx: px * 100, gy: py * 100, active: true });
  };

  const handleMouseLeave = () => {
    setTilt({ rx: baseRotateX, ry: 0, gx: 50, gy: 50, active: false });
  };

  return (
    <div
      ref={containerRef}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className={`codesync-perspective ${className}`}
    >
      <div
        className="codesync-preserve-3d transition-transform duration-300 ease-out will-change-transform relative"
        style={
          motionAllowed
            ? {
                transform: `rotateX(${tilt.rx.toFixed(2)}deg) rotateY(${tilt.ry.toFixed(2)}deg)`,
              }
            : undefined
        }
      >
        {motionAllowed && tilt.active && (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 rounded-[18px] z-20 transition-opacity duration-300"
            style={{
              background: `radial-gradient(520px circle at ${tilt.gx}% ${tilt.gy}%, rgba(124, 227, 160, 0.08), transparent 60%)`,
            }}
          />
        )}
        {children}
      </div>
    </div>
  );
};
