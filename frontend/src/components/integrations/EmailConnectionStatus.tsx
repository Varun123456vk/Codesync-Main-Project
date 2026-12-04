import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Loader2,
  ShieldAlert,
  Unplug,
} from 'lucide-react';
import type { EmailConnectionState } from '../../types';
import { StatusBadge } from '../common/TerraUI';

interface EmailConnectionStatusProps {
  status: EmailConnectionState | string;
}

const STATUS_MAP: Record<
  string,
  {
    label: string;
    tone: 'green' | 'amber' | 'neutral';
    icon: React.ReactNode;
  }
> = {
  not_connected: {
    label: 'Not connected',
    tone: 'neutral',
    icon: <Unplug size={11} />,
  },
  connecting: {
    label: 'Connecting...',
    tone: 'amber',
    icon: <Loader2 size={11} className="animate-spin" />,
  },
  connected: {
    label: 'Connected',
    tone: 'green',
    icon: <CheckCircle2 size={11} />,
  },
  expired: {
    label: 'Connection expired',
    tone: 'amber',
    icon: <Clock size={11} />,
  },
  auth_failed: {
    label: 'Authentication failed',
    tone: 'amber',
    icon: <ShieldAlert size={11} />,
  },
  disconnecting: {
    label: 'Disconnecting...',
    tone: 'amber',
    icon: <Loader2 size={11} className="animate-spin" />,
  },
  disconnected: {
    label: 'Disconnected',
    tone: 'neutral',
    icon: <AlertTriangle size={11} />,
  },
};

export const EmailConnectionStatus: React.FC<EmailConnectionStatusProps> = ({
  status,
}) => {
  const cfg = STATUS_MAP[status] || STATUS_MAP.not_connected;
  return (
    <StatusBadge tone={cfg.tone}>
      <span className="inline-flex items-center gap-1">{cfg.icon}{cfg.label}</span>
    </StatusBadge>
  );
};
