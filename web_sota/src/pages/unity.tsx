import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { API_BASE } from "../lib/api";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Monitor } from "lucide-react";

export function Unity() {
    const [engine, setEngine] = useState<string | null>(null);
    const [offline, setOffline] = useState(false);

    useEffect(() => {
        const refresh = () =>
            fetch(API_BASE + "/api/v1/status")
                .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
                .then((d: { unity_engine?: string }) => { setEngine(d.unity_engine ?? null); setOffline(false); })
                .catch(() => { setEngine(null); setOffline(true); });
        refresh();
        const iv = setInterval(refresh, 5000);
        return () => clearInterval(iv);
    }, []);

    const on = engine === "connected";

    return (
        <div className="space-y-6">
            <div className="flex items-center justify-between">
                <div>
                    <h2 className="text-2xl font-bold tracking-tight text-white">Unity Bridge</h2>
                    <p className="text-slate-400">What the backend reports about its Unity output</p>
                </div>
                <Badge className={on ? 'bg-emerald-500/10 text-emerald-500' : 'bg-slate-800 text-slate-400'}>
                    {offline ? 'BACKEND OFFLINE' : on ? 'OSC OUTPUT ON' : 'OSC OUTPUT OFF'}
                </Badge>
            </div>

            <Card className="border-slate-800 bg-slate-950/50">
                <CardHeader className="pb-2">
                    <CardDescription className="text-[10px] uppercase font-bold tracking-widest text-slate-500">
                        Reported state
                    </CardDescription>
                    <CardTitle className="text-2xl font-bold text-white uppercase">{engine ?? "-"}</CardTitle>
                </CardHeader>
                <CardContent>
                    <div className="text-xs text-slate-400">
                        "connected" only means OSC output is enabled in the backend. It does not prove a Unity
                        instance is running or receiving.
                    </div>
                </CardContent>
            </Card>

            <Card className="border-slate-800 bg-slate-950/50">
                <CardHeader>
                    <CardTitle className="text-lg flex items-center gap-2">
                        <Monitor className="h-5 w-5 text-slate-500" />
                        Not available yet
                    </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 text-sm text-slate-400">
                    <p>
                        There is no viewport, frame capture, or launch and terminate control on this page:
                        none of them is wired to the backend.
                    </p>
                    <p>
                        The Unity tools (unity_integration, unity_window_manager, unity_config_manager) can be run
                        by hand from the{" "}
                        <Link to="/tools" className="text-blue-400 hover:underline">Tools Hub</Link>.
                    </p>
                </CardContent>
            </Card>
        </div>
    );
}
