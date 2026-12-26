import { useState } from 'react';
import { Sidebar } from './sidebar';
import { Topbar } from './topbar';
import { useBackendConnection } from '@/lib/connection';
// import { Toaster } from '@/components/ui/toaster';

interface AppLayoutProps {
    children: React.ReactNode;
}

export function AppLayout({ children }: AppLayoutProps) {
    const { state, loadKey } = useBackendConnection();
    // Persisted sidebar state, read once on first render.
    const [collapsed, setCollapsed] = useState(() => {
        try {
            return localStorage.getItem('sidebar-collapsed') === 'true';
        } catch {
            return false;
        }
    });

    const handleToggle = () => {
        const newState = !collapsed;
        setCollapsed(newState);
        localStorage.setItem('sidebar-collapsed', String(newState));
    };

    return (
        <div className="flex min-h-screen flex-col bg-slate-950 text-slate-50 font-sans selection:bg-emerald-500/30">
            <div className="flex flex-1 overflow-hidden">
                <Sidebar collapsed={collapsed} onToggle={handleToggle} />
                <div className="flex flex-1 flex-col overflow-hidden">
                    <Topbar connection={state} />
                    <main className="flex-1 overflow-y-auto p-6 scroll-smooth">
                        <div key={loadKey} className="mx-auto max-w-7xl animate-in fade-in duration-500">
                            {children}
                        </div>
                    </main>
                </div>
            </div>
            {/* <Toaster /> */}
        </div>
    );
}
