'use client';

import { APPS_CATALOG } from '@/common/apps-catalog';
import { LayoutGrid, ExternalLink, HelpCircle, Moon, Sun } from 'lucide-react';
import * as DropdownMenu from '@radix-ui/react-dropdown-menu';
import { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { API_BASE } from '@/lib/api';
import { restartBackend, type ConnectionState } from '@/lib/connection';
import { pageTitle } from './nav-items';

// EXPERIMENTAL light mode (invert hack). Not fleet standard — see index.css.
// Toggling `.dark` off the root flips the invert filter; persisted so the
// choice survives reloads. Delete this + the CSS block to revert.
const THEME_KEY = 'avatar-light-mode';

function useExperimentalTheme() {
    const [light, setLight] = useState(() => {
        try {
            return localStorage.getItem(THEME_KEY) === '1';
        } catch {
            return false;
        }
    });

    useEffect(() => {
        document.documentElement.classList.toggle('dark', !light);
        try {
            localStorage.setItem(THEME_KEY, light ? '1' : '0');
        } catch {
            // ignore storage errors
        }
    }, [light]);

    return { light, toggle: () => setLight((v) => !v) };
}

const CONNECTION_LOOK: Record<ConnectionState, { label: string; pill: string; dot: string }> = {
    connected: { label: 'Backend online', pill: 'border-emerald-500/20 bg-emerald-500/10 text-emerald-500', dot: 'bg-emerald-500' },
    connecting: { label: 'Connecting...', pill: 'border-amber-500/20 bg-amber-500/10 text-amber-500', dot: 'bg-amber-500 animate-pulse' },
    offline: { label: 'Backend offline', pill: 'border-red-500/20 bg-red-500/10 text-red-400', dot: 'bg-red-500' },
};

export function Topbar({ connection }: { connection: ConnectionState }) {
    const { light, toggle } = useExperimentalTheme();
    const { pathname } = useLocation();
    return (
        <header className="flex h-14 items-center justify-between border-b border-slate-800 bg-slate-950/50 px-6 backdrop-blur-xl">
            <div className="flex items-center gap-4">
                <h1 className="text-sm font-medium text-slate-400">
                    Navigation / <span className="text-slate-100">{pageTitle(pathname)}</span>
                </h1>
            </div>

            <div className="flex items-center gap-2">
                {/* Day mode toggle */}
                <button
                    type="button"
                    onClick={toggle}
                    className="flex h-8 w-8 items-center justify-center rounded-md border border-slate-800 bg-slate-900/50 text-slate-400 hover:bg-slate-800 hover:text-white transition-colors"
                    title={light ? "Switch to dark (experimental light mode)" : "Switch to light (experimental, ugly)"}
                    aria-label="Toggle light mode (experimental)"
                >
                    {light ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
                </button>

                {/* System Status Indicator */}
                {connection === 'offline' && API_BASE && (
                    <button
                        type="button"
                        onClick={() => restartBackend().catch((e) => window.alert(`Could not start the backend: ${e}`))}
                        className="rounded-md border border-slate-800 bg-slate-900/50 px-3 py-1 text-xs text-slate-300 hover:bg-slate-800"
                    >
                        Restart backend
                    </button>
                )}
                <div
                    data-testid="backend-status"
                    className={`mr-4 flex items-center gap-2 rounded-full border px-3 py-1 text-xs ${CONNECTION_LOOK[connection].pill}`}
                >
                    <span className={`h-2 w-2 rounded-full ${CONNECTION_LOOK[connection].dot}`} />
                    {CONNECTION_LOOK[connection].label}
                </div>

                {/* Global Apps Navigation */}
                <DropdownMenu.Root>
                    <DropdownMenu.Trigger asChild>
                        <button type="button" className="flex items-center gap-2 rounded-md border border-slate-800 bg-slate-900/50 px-3 py-1.5 text-sm text-slate-300 hover:bg-slate-800 transition-colors focus:outline-none focus:ring-2 focus:ring-slate-700">
                            <LayoutGrid className="h-4 w-4" />
                            Apps
                        </button>
                    </DropdownMenu.Trigger>

                    <DropdownMenu.Portal>
                        <DropdownMenu.Content
                            className="z-50 min-w-[220px] animate-in fade-in zoom-in-95 data-[side=bottom]:slide-in-from-top-2 rounded-md border border-slate-800 bg-slate-950 p-1 shadow-xl"
                            sideOffset={5}
                            align="end"
                        >
                            <DropdownMenu.Label className="px-2 py-1.5 text-xs font-semibold text-slate-500">
                                Switch Application
                            </DropdownMenu.Label>

                            <div className="h-px bg-slate-800 my-1" />

                            {APPS_CATALOG.map((app) => (
                                <DropdownMenu.Item key={app.id} asChild>
                                    <a
                                        href={app.url ?? `http://localhost:${app.port}`}
                                        className="flex w-full select-none items-center rounded-sm px-2 py-1.5 text-sm text-slate-300 hover:bg-slate-800 hover:text-white focus:bg-slate-800 focus:text-white outline-none cursor-pointer"
                                    >
                                        <app.icon className="mr-2 h-4 w-4 text-slate-400" />
                                        <span>{app.label ?? app.name}</span>
                                        <ExternalLink className="ml-auto h-3 w-3 opacity-50" />
                                    </a>
                                </DropdownMenu.Item>
                            ))}
                        </DropdownMenu.Content>
                    </DropdownMenu.Portal>
                </DropdownMenu.Root>

                <Link to="/help" aria-label="Help" className="flex h-8 w-8 items-center justify-center rounded-md border border-slate-800 bg-slate-900/50 text-slate-400 hover:bg-slate-800 hover:text-white transition-colors">
                    <HelpCircle className="h-4 w-4" />
                </Link>
            </div>
        </header>
    );
}
