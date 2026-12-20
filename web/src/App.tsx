import { useEffect } from 'react';
import { usePangatStore } from './store/usePangatStore';
import { Courtyard3D } from './scene/Courtyard3D';
import { Fallback2D } from './components/Fallback2D';
import { GlassHUD } from './components/GlassHUD';
import { ConflictModal } from './components/ConflictModal';
import { ErrorBoundary } from './components/ErrorBoundary';

export default function App() {
  const viewMode = usePangatStore((s) => s.viewMode);
  const setWebglFailed = usePangatStore((s) => s.setWebglFailed);
  const initPlan = usePangatStore((s) => s.initPlan);

  useEffect(() => {
    // Load live AWS API plan automatically if VITE_API_URL is configured
    if (import.meta.env.VITE_API_URL) {
      void initPlan('demo');
    }
  }, [initPlan]);

  return (
    <main className="relative w-screen h-screen overflow-hidden bg-[#060913]">
      {viewMode === '3d' ? (
        <ErrorBoundary onError={() => setWebglFailed(true)} fallback={<Fallback2D />}>
          <Courtyard3D />
        </ErrorBoundary>
      ) : (
        <Fallback2D />
      )}

      <GlassHUD />
      <ConflictModal />
    </main>
  );
}
