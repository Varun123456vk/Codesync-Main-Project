import React from 'react';
import { StatusBadge } from '../../common/TerraUI';

interface Feature3DCardProps {
  icon: React.ReactNode;
  iconBgClass: string;
  badgeLabel: string;
  badgeTone?: 'green' | 'amber' | 'neutral' | 'blue';
  title: string;
  description: string;
  visual: React.ReactNode;
}

export const Feature3DCard: React.FC<Feature3DCardProps> = ({
  icon,
  iconBgClass,
  badgeLabel,
  badgeTone = 'green',
  title,
  description,
  visual,
}) => {
  return (
    <article className="group codesync-perspective">
      <div className="h-full bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) flex flex-col justify-between gap-4 transition-all duration-300 ease-out group-hover:-translate-y-1.5 group-hover:shadow-[0_18px_40px_rgba(36,40,33,0.10)] group-hover:border-[#4A7C59]/45 codesync-preserve-3d">
        <div>
          <div className="flex items-center justify-between mb-3">
            <span
              className={`w-9 h-9 rounded-[10px] ${iconBgClass} flex items-center justify-center transition-transform duration-300 group-hover:scale-105`}
            >
              {icon}
            </span>
            <StatusBadge tone={badgeTone}>{badgeLabel}</StatusBadge>
          </div>
          <h3 className="text-[17px] font-semibold text-[#242821]">{title}</h3>
          <p className="mt-1.5 text-[13.5px] text-[#6F7169] leading-relaxed">{description}</p>
        </div>

        <div className="transition-transform duration-300 ease-out group-hover:translate-y-[-2px] group-hover:scale-[1.01]">
          {visual}
        </div>
      </div>
    </article>
  );
};
