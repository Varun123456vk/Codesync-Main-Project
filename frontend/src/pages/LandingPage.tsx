import React from 'react';
import { useAuth } from '../context/AuthContext';
import { LandingNavbar } from '../components/landing/LandingNavbar';
import { HeroSection } from '../components/landing/HeroSection';
import { ProductValueSection } from '../components/landing/ProductValueSection';
import { CollaborationShowcaseSection } from '../components/landing/CollaborationShowcaseSection';
import { AiWorkflowAndDebugSection } from '../components/landing/AiWorkflowAndDebugSection';
import { ExecutionAndLanguagesSection } from '../components/landing/ExecutionAndLanguagesSection';
import { GitHubSecurityHowItWorksFooter } from '../components/landing/GitHubSecurityHowItWorksFooter';

export const LandingPage: React.FC = () => {
  const { isAuthenticated } = useAuth();

  return (
    <div className="min-h-screen bg-[#FAF6F0] text-[#242821] flex flex-col">
      <LandingNavbar isAuthenticated={isAuthenticated} />
      <main className="flex-1">
        <HeroSection isAuthenticated={isAuthenticated} />
        <ProductValueSection />
        <CollaborationShowcaseSection />
        <AiWorkflowAndDebugSection />
        <ExecutionAndLanguagesSection />
        <GitHubSecurityHowItWorksFooter isAuthenticated={isAuthenticated} />
      </main>
    </div>
  );
};
