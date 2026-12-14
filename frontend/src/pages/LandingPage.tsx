import Footer from "../components/layout/Footer";
import Navbar from "../components/layout/Navbar";
import CtaSection from "../components/landing/CtaSection";
import FeaturesSection from "../components/landing/FeaturesSection";
import HeroSection from "../components/landing/HeroSection";
import HowItWorksSection from "../components/landing/HowItWorksSection";
import ProblemSolutionSection from "../components/landing/ProblemSolutionSection";

/**
 * Main public landing page showcasing LifePilot AI's adaptive planning experience.
 */
export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[#050816] text-slate-100">
      <Navbar />
      <main>
        <HeroSection />
        <ProblemSolutionSection />
        <FeaturesSection />
        <HowItWorksSection />
        <CtaSection />
      </main>
      <Footer />
    </div>
  );
}
