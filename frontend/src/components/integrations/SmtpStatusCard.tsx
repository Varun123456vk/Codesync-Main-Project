import React, { useCallback, useContext, useEffect, useState } from 'react';
import { CheckCircle2, Mail, RefreshCw, Send, ShieldCheck } from 'lucide-react';
import { AuthContext } from '../../context/AuthContext';
import { adminEmailApi } from '../../services/api';
import type { SmtpStatusResponse } from '../../types';
import { PrimaryButton, StatusBadge } from '../common/TerraUI';

export const SmtpStatusCard: React.FC = () => {
  const user = useContext(AuthContext)?.user ?? null;
  const [smtpStatus, setSmtpStatus] = useState<SmtpStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);
  const [testRecipient, setTestRecipient] = useState(user?.email || '');
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminEmailApi.status();
      setSmtpStatus(res);
      setForbidden(false);
    } catch (err: any) {
      if (err?.response?.status === 403) {
        setForbidden(true);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  useEffect(() => {
    if (!testRecipient && user?.email) {
      setTestRecipient(user.email);
    }
  }, [user?.email, testRecipient]);

  if (loading || forbidden || !smtpStatus) return null;

  const handleTest = async (e: React.FormEvent) => {
    e.preventDefault();
    setTesting(true);
    setTestResult(null);
    try {
      const res = await adminEmailApi.test(testRecipient.trim() || undefined);
      setSmtpStatus(res.status);
      setTestResult({ ok: res.ok, message: res.message });
    } catch (err: any) {
      setTestResult({
        ok: false,
        message: err?.response?.data?.detail || 'SMTP test request failed.',
      });
    } finally {
      setTesting(false);
    }
  };

  return (
    <section className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="w-10 h-10 rounded-[10px] bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center shrink-0">
            <Mail size={18} />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="font-serif-editorial text-[19px] font-semibold text-[#242821]">
                Official System Email (Gmail SMTP)
              </h3>
              <StatusBadge tone={smtpStatus.configured ? 'green' : 'amber'}>
                {smtpStatus.configured ? 'SMTP Configured' : 'Not Configured'}
              </StatusBadge>
            </div>
            <p className="text-[12.5px] text-[#6F7169] mt-0.5">
              Used by FastAPI for CodeSync workspace invitations and collaboration notifications.
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => void loadStatus()}
          className="inline-flex items-center gap-1 text-[12px] font-medium text-[#4A7C59] hover:underline cursor-pointer"
        >
          <RefreshCw size={12} /> Refresh Status
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-[12px] bg-[#FAF6F0] border border-[#E6DED1] p-3.5 text-[12px]">
        <div>
          <div className="text-[#6F7169]">Delivery Channel</div>
          <div className="font-semibold text-[#242821] mt-0.5 truncate">
            Backend System Email (FastAPI)
          </div>
        </div>
        <div>
          <div className="text-[#6F7169]">Last Test Status</div>
          <div className="mt-0.5 flex items-center gap-1.5 font-medium text-[#242821]">
            <ShieldCheck size={13} className="text-[#4A7C59]" />
            <span className="capitalize">{smtpStatus.last_test_status.replace('_', ' ')}</span>
            {smtpStatus.last_test_at && (
              <span className="text-[11px] text-[#8E9087]">
                • {new Date(smtpStatus.last_test_at).toLocaleTimeString()}
              </span>
            )}
          </div>
        </div>
      </div>

      {smtpStatus.last_error && (
        <div className="rounded-[10px] bg-[#FDECEB] border border-[#F5C6C3] px-3.5 py-2 text-[12px] text-[#9E3530]">
          Last delivery error: {smtpStatus.last_error}
        </div>
      )}

      {testResult && (
        <div
          className={`rounded-[10px] px-3.5 py-2.5 text-[12.5px] border flex items-center gap-2 ${
            testResult.ok
              ? 'bg-[#E5F3E9] border-[#CBEAD2] text-[#2F6340]'
              : 'bg-[#FDECEB] border-[#F5C6C3] text-[#9E3530]'
          }`}
        >
          {testResult.ok && <CheckCircle2 size={15} className="shrink-0" />}
          <span>{testResult.message}</span>
        </div>
      )}

      <form onSubmit={handleTest} className="flex flex-wrap items-center gap-2.5">
        <input
          type="email"
          value={testRecipient}
          onChange={(e) => setTestRecipient(e.target.value)}
          placeholder="Recipient email for SMTP test..."
          className="flex-1 min-w-[220px] px-3.5 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] focus:outline-none focus:border-[#4A7C59]"
        />
        <PrimaryButton
          type="submit"
          loading={testing}
          loadingText="Testing SMTP..."
          className="!py-2 !px-4 !text-[12.5px]"
        >
          <Send size={13} />
          <span>Test SMTP &amp; Send Email</span>
        </PrimaryButton>
      </form>
    </section>
  );
};
