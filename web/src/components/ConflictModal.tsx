import { AnimatePresence, motion } from 'framer-motion';
import { AlertTriangle, RefreshCw, ShieldAlert } from 'lucide-react';
import { usePangatStore } from '../store/usePangatStore';

export function ConflictModal() {
  const conflictModal = usePangatStore((s) => s.conflictModal);
  const dismissConflict = usePangatStore((s) => s.dismissConflict);

  return (
    <AnimatePresence>
      {conflictModal.open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-sm p-4"
        >
          <motion.div
            initial={{ scale: 0.9, y: 12, x: 0 }}
            animate={{
              scale: 1,
              y: 0,
              x: [0, -10, 10, -7, 7, -3, 3, 0],
            }}
            exit={{ scale: 0.92, opacity: 0 }}
            transition={{
              scale: { type: 'spring', stiffness: 400, damping: 24 },
              x: { duration: 0.45, ease: 'easeInOut' },
            }}
            className="glass-panel max-w-md w-full rounded-2xl p-6 border border-red-400/50 shadow-2xl shadow-red-950/60"
          >
            <div className="flex items-start gap-3">
              <div className="p-2.5 rounded-xl bg-red-500/20 border border-red-400/40 shrink-0">
                <ShieldAlert className="w-6 h-6 text-red-400" />
              </div>
              <div>
                <div className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-red-500/20 border border-red-400/40 text-red-200 text-[10px] font-bold tracking-wider uppercase mb-1.5">
                  <AlertTriangle className="w-3 h-3" />
                  HTTP 409 · VERSION_CONFLICT
                </div>
                <h2 className="text-lg font-bold text-white leading-snug">
                  Co-Planner Saved a Newer Version
                </h2>
                <p className="text-xs text-slate-300 mt-1.5 leading-relaxed">
                  {conflictModal.message}
                </p>
              </div>
            </div>

            <div className="mt-4 p-3 rounded-xl bg-slate-950/70 border border-slate-700/60 font-mono text-[11px] text-slate-300 flex items-center justify-between">
              <span>
                Your tab: <strong className="text-amber-300">v{conflictModal.expectedVersion}</strong>
              </span>
              <span className="text-slate-500">→</span>
              <span>
                DynamoDB: <strong className="text-emerald-300">v{conflictModal.actualVersion}</strong>
              </span>
            </div>

            <p className="text-[11px] text-slate-400 mt-3 leading-relaxed">
              Protected by <code className="text-amber-200">ConditionExpression: #v = :expected</code> so silent overwrites can never corrupt printed seating cards.
            </p>

            <div className="mt-5 flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => dismissConflict(false)}
                className="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-300 hover:text-white border border-slate-700/80 hover:bg-slate-800/60 transition-colors cursor-pointer"
              >
                Keep Viewing
              </button>
              <button
                type="button"
                onClick={() => dismissConflict(true)}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-500 transition-colors flex items-center gap-1.5 shadow-lg shadow-emerald-950/50 cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Reload Latest (v{conflictModal.actualVersion})
              </button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
