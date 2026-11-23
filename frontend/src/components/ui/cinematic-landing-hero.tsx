import type { HTMLAttributes, ReactNode } from 'react';
import { cn } from '../../lib/utils';
import { Link } from 'react-router-dom';
import { Package, ReceiptText, ArrowRight } from 'lucide-react';
import './cinematic-hero.css';

export interface CinematicHeroProps extends HTMLAttributes<HTMLDivElement> {
  brandName?: string;
  tagline1?: string;
  tagline2?: string;
  cardHeading?: string;
  cardDescription?: ReactNode;
  metricValue?: number;
  metricLabel?: string;
  ctaHeading?: string;
  ctaDescription?: string;
}

export function CinematicHero({
  brandName = 'RestroPilot',
  tagline1 = 'Run the service.',
  tagline2 = 'Know the details.',
  cardHeading = 'Your restaurant. In focus.',
  cardDescription = (
    <>
      See saved stock, review orders and follow Assistant evidence back to your
      restaurant records. This preview uses sample data.
    </>
  ),
  metricValue = 5000,
  metricLabel = 'Grams of rice · sample',
  ctaHeading = 'Ready for the next service?',
  ctaDescription = 'Sign in to your restaurant account or explore the sample workspace.',
  className,
  ...props
}: CinematicHeroProps) {
  return (
    <div className={cn('cinematic-hero', className)} {...props}>
      <div className="hero-intro">
        <div className="hero-text-wrapper">
          <p className="hero-eyebrow">RESTAURANT OPERATIONS / SAMPLE PREVIEW</p>
          <h1 className="cinematic-title">
            <span className="text-track">{tagline1}</span>
            <span className="text-days">{tagline2}</span>
          </h1>
        </div>
        <div className="cta-wrapper">
          <h2 className="sr-only">{ctaHeading}</h2>
          <p>{ctaDescription}</p>
          <div className="hero-actions">
            <Link
              to="/dashboard/demo"
              className="btn-modern-light cinematic-cta"
            >
              Explore the demo <ArrowRight size={20} aria-hidden="true" />
            </Link>
            <Link to="/login" className="btn-modern-dark cinematic-cta">
              Sign in <ArrowRight size={20} aria-hidden="true" />
            </Link>
          </div>
        </div>
      </div>
      <div className="hero-preview">
        <div className="main-card premium-depth-card">
          <div className="hero-preview-grid">
            {/* 1. TOP (Mobile) / RIGHT (Desktop): BRAND NAME */}
            <div className="card-right-text order-1 lg:order-3 flex justify-center lg:justify-end z-20 w-full">
              <h2 className="text-6xl md:text-[6rem] lg:text-[8rem] font-black uppercase tracking-tighter text-card-silver-matte lg:mt-0">
                {brandName}
              </h2>
            </div>

            {/* 2. MIDDLE (Mobile) / CENTER (Desktop): IPHONE MOCKUP */}
            <div className="mockup-scroll-wrapper order-2 lg:order-2 relative w-full h-[380px] lg:h-[600px] flex items-center justify-center z-10">
              <div className="relative w-full h-full flex items-center justify-center">
                {/* The iPhone Bezel */}
                <div className="relative w-[280px] h-[580px] rounded-[3rem] iphone-bezel flex flex-col">
                  {/* Physical Hardware Buttons */}
                  <div
                    className="absolute top-[120px] -left-[3px] w-[3px] h-[25px] hardware-btn rounded-l-md z-0"
                    aria-hidden="true"
                  />
                  <div
                    className="absolute top-[160px] -left-[3px] w-[3px] h-[45px] hardware-btn rounded-l-md z-0"
                    aria-hidden="true"
                  />
                  <div
                    className="absolute top-[220px] -left-[3px] w-[3px] h-[45px] hardware-btn rounded-l-md z-0"
                    aria-hidden="true"
                  />
                  <div
                    className="absolute top-[170px] -right-[3px] w-[3px] h-[70px] hardware-btn rounded-r-md z-0 scale-x-[-1]"
                    aria-hidden="true"
                  />

                  {/* Inner Screen Container */}
                  <div className="absolute inset-[7px] bg-[#050914] rounded-[2.5rem] overflow-hidden shadow-[inset_0_0_15px_rgba(0,0,0,1)] text-white z-10">
                    <div
                      className="absolute inset-0 screen-glare z-40 pointer-events-none"
                      aria-hidden="true"
                    />

                    {/* Dynamic Island Notch */}
                    <div className="absolute top-[5px] left-1/2 -translate-x-1/2 w-[100px] h-[28px] bg-black rounded-full z-50 flex items-center justify-end px-3 shadow-[inset_0_-1px_2px_rgba(255,255,255,0.1)]">
                      <div className="w-1.5 h-1.5 rounded-full bg-green-500 shadow-[0_0_8px_rgba(34,197,94,0.8)]" />
                    </div>

                    {/* App Interface */}
                    <div className="relative w-full h-full pt-12 px-5 pb-8 flex flex-col">
                      <div className="phone-widget flex justify-between items-center mb-8">
                        <div className="flex flex-col">
                          <span className="text-[10px] text-neutral-400 uppercase tracking-widest font-bold mb-1">
                            SAMPLE WORKSPACE
                          </span>
                          <span className="text-xl font-bold tracking-tight text-white drop-shadow-md">
                            Inventory
                          </span>
                        </div>
                        <div className="w-9 h-9 rounded-full bg-white/5 text-neutral-200 flex items-center justify-center font-bold text-sm border border-white/10 shadow-lg shadow-black/50">
                          RP
                        </div>
                      </div>

                      <div className="phone-widget relative w-44 h-44 mx-auto flex items-center justify-center mb-8 drop-shadow-[0_15px_25px_rgba(0,0,0,0.8)]">
                        <svg
                          className="absolute inset-0 w-full h-full"
                          aria-hidden="true"
                        >
                          <circle
                            cx="88"
                            cy="88"
                            r="64"
                            fill="none"
                            stroke="rgba(255,255,255,0.03)"
                            strokeWidth="12"
                          />
                          <circle
                            className="progress-ring"
                            cx="88"
                            cy="88"
                            r="64"
                            fill="none"
                            stroke="#3B82F6"
                            strokeWidth="12"
                          />
                        </svg>
                        <div className="text-center z-10 flex flex-col items-center">
                          <span className="counter-val text-4xl font-extrabold tracking-tighter text-white">
                            {metricValue.toLocaleString('en-US')}
                          </span>
                          <span className="text-[8px] text-blue-100 uppercase tracking-[0.1em] font-bold mt-0.5">
                            {metricLabel}
                          </span>
                        </div>
                      </div>

                      <div className="space-y-3">
                        <div className="phone-widget widget-depth rounded-2xl p-3 flex items-center">
                          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-500/20 to-blue-600/5 flex items-center justify-center mr-3 border border-blue-400/20 shadow-inner">
                            <svg
                              className="w-4 h-4 text-blue-400 drop-shadow-md"
                              fill="none"
                              stroke="currentColor"
                              viewBox="0 0 24 24"
                              aria-hidden="true"
                            >
                              <path
                                strokeLinecap="round"
                                strokeLinejoin="round"
                                strokeWidth="2"
                                d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"
                              />
                            </svg>
                          </div>
                          <div className="flex-1">
                            <strong className="block text-sm text-white">
                              Chickpeas
                            </strong>
                            <span className="text-xs text-blue-100">
                              3,000.00 grams
                            </span>
                          </div>
                        </div>
                        <div className="phone-widget widget-depth rounded-2xl p-3 flex items-center">
                          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-emerald-500/20 to-emerald-600/5 flex items-center justify-center mr-3 border border-emerald-400/20 shadow-inner">
                            <svg
                              className="w-4 h-4 text-emerald-400 drop-shadow-md"
                              fill="none"
                              stroke="currentColor"
                              viewBox="0 0 24 24"
                              aria-hidden="true"
                            >
                              <path
                                strokeLinecap="round"
                                strokeLinejoin="round"
                                strokeWidth="2"
                                d="M5 13l4 4L19 7"
                              />
                            </svg>
                          </div>
                          <div className="flex-1">
                            <strong className="block text-sm text-white">
                              Tomato
                            </strong>
                            <span className="text-xs text-blue-100">
                              2,000.00 grams
                            </span>
                          </div>
                        </div>
                      </div>

                      <div className="absolute bottom-2 left-1/2 -translate-x-1/2 w-[120px] h-[4px] bg-white/20 rounded-full shadow-[0_1px_2px_rgba(0,0,0,0.5)]" />
                    </div>
                  </div>
                </div>

                {/* Floating Glass Badges */}
                <div className="floating-badge preview-stock-badge absolute flex floating-ui-badge rounded-xl lg:rounded-2xl p-3 lg:p-4 items-center gap-3 lg:gap-4 z-30">
                  <div className="w-8 h-8 lg:w-10 lg:h-10 rounded-full bg-gradient-to-b from-blue-500/20 to-blue-900/10 flex items-center justify-center border border-blue-400/30 shadow-inner">
                    <span
                      className="text-base lg:text-xl drop-shadow-lg"
                      aria-hidden="true"
                    >
                      <Package size={20} />
                    </span>
                  </div>
                  <div>
                    <p className="text-white text-xs lg:text-sm font-bold tracking-tight">
                      Saved inventory
                    </p>
                    <p className="text-blue-100 text-[10px] lg:text-xs font-medium">
                      Quantity with units
                    </p>
                  </div>
                </div>

                <div className="floating-badge preview-source-badge absolute flex floating-ui-badge rounded-xl lg:rounded-2xl p-3 lg:p-4 items-center gap-3 lg:gap-4 z-30">
                  <div className="w-8 h-8 lg:w-10 lg:h-10 rounded-full bg-gradient-to-b from-indigo-500/20 to-indigo-900/10 flex items-center justify-center border border-indigo-400/30 shadow-inner">
                    <span
                      className="text-base lg:text-lg drop-shadow-lg"
                      aria-hidden="true"
                    >
                      <ReceiptText size={20} />
                    </span>
                  </div>
                  <div>
                    <p className="text-white text-xs lg:text-sm font-bold tracking-tight">
                      Source records
                    </p>
                    <p className="text-blue-100 text-[10px] lg:text-xs font-medium">
                      Follow the evidence
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {/* 3. BOTTOM (Mobile) / LEFT (Desktop): ACCOUNTABILITY TEXT */}
            <div className="card-left-text order-3 lg:order-1 flex flex-col justify-center text-center lg:text-left z-20 w-full lg:max-w-none px-4 lg:px-0">
              <h3 className="text-white text-2xl md:text-3xl lg:text-4xl font-bold mb-0 lg:mb-5 tracking-tight">
                {cardHeading}
              </h3>
              <p className="text-blue-100 text-sm md:text-base lg:text-lg font-normal leading-relaxed mx-auto lg:mx-0 max-w-sm lg:max-w-none">
                {cardDescription}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
