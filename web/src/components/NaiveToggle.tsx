import { motion } from 'framer-motion';
import { Flame, Sparkles } from 'lucide-react';
import { usePangatStore } from '../store/usePangatStore';

export function NaiveToggle() {
  const showNaiveChaos = usePangatStore((s) => s.showNaiveChaos);
  const setShowNaiveChaos = usePangatStore((s) => s.setShowNaiveChaos);
  const lastRun = usePangatStore((s) => s.lastRun);
  const preset = usePangatStore((s) => s.preset);

  const deltaCount = lastRun?.delta_churn ?? 6;
  const naiveCount = lastRun?.naive_churn ?? (preset === 'demo400' ? 378 : 194);

  return (
    <div className="glass-panel rounded-2xl p-1.5 flex items-center gap-1 shadow-2xl">
      <button
        type="button"
        onClick={() => setShowNaiveChaos(false)}
        className={`relative px-3 py-1.5 rounded-xl text-xs font-semibold transition-colors flex items-center gap-1.5 cursor-pointer ${
          !showNaiveChaos ? 'text-emerald-100' : 'text-slate-400 hover:text-slate-200'
        }`}
      >
        {!showNaiveChaos && (
          <motion.div
            layoutId="arcModePill"
            transition={{ type: 'spring', stiffness: 420, damping: 30 }}
            className="absolute inset-0 rounded-xl bg-emerald-500/25 border border-emerald-400/60 shadow-inner"
          />
        )}
        <Sparkles className="w-3.5 h-3.5 relative z-10 text-emerald-400" />
        <span className="relative z-10">Pangat Delta · {deltaCount}</span>
      </button>

      <button
        type="button"
        onClick={() => setShowNaiveChaos(true)}
        className={`relative px-3 py-1.5 rounded-xl text-xs font-semibold transition-colors flex items-center gap-1.5 cursor-pointer ${
          showNaiveChaos ? 'text-red-100' : 'text-slate-400 hover:text-slate-200'
        }`}
      >
        {showNaiveChaos && (
          <motion.div
            layoutId="arcModePill"
            transition={{ type: 'spring', stiffness: 420, damping: 30 }}
            className="absolute inset-0 rounded-xl bg-red-500/30 border border-red-400/70 shadow-inner"
          />
        )}
        <Flame className="w-3.5 h-3.5 relative z-10 text-red-400" />
        <span className="relative z-10">Naive Chaos · {naiveCount}</span>
      </button>
    </div>
  );
}
