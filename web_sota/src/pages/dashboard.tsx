import { useState, useEffect } from "react";
import { API_BASE } from "../lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Activity, GitMerge, Box, Cpu, Shield } from "lucide-react";
import { Badge } from "@/components/ui/badge";

interface SystemStatus {
    active_avatars?: number;
    system_load_pct?: number;
    unity_engine?: string;
    vrchat_bridge?: string;
    osc_pipeline?: string;
}

export function Dashboard() {
    const [status, setStatus] = useState<SystemStatus>({
        active_avatars: 0,
        system_load_pct: 0,
        unity_engine: "loading...",
        vrchat_bridge: "loading...",
        osc_pipeline: "loading...",
    });

    const [version, setVersion] = useState<string | null>(null);

    useEffect(() => {
        const fetchStatus = async () => {
            try {
                const response = await fetch(API_BASE + "/api/v1/status");
                if (response.ok) {
                    const data = await response.json();
                    setStatus(data);
                }
            } catch (error) {
                console.error("Failed to fetch status:", error);
            }
        };

        fetch(API_BASE + "/api/v1/health")
            .then((r) => (r.ok ? r.json() : null))
            .then((d) => setVersion(d?.version ?? null))
            .catch(() => setVersion(null));

        fetchStatus();
        const interval = setInterval(fetchStatus, 5000);
        return () => clearInterval(interval);
    }, []);

    return (
        <div className="space-y-6">
            <div className="flex items-center justify-between">
                <div>
                    <h2 className="text-3xl font-bold tracking-tight text-white bg-gradient-to-r from-emerald-400 to-blue-500 bg-clip-text text-transparent">
                        Avatar System Dashboard
                    </h2>
                    <p className="text-slate-400">Live status from the backend</p>
                </div>
                {version && (
                    <div className="flex gap-2">
                        <Badge variant="outline" className="border-emerald-500/20 text-emerald-400">
                            v{version}
                        </Badge>
                    </div>
                )}
            </div>

            {/* KPI Cards */}
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
                <Card className="border-slate-800 bg-slate-950/40 backdrop-blur-xl hover:border-emerald-500/30 transition-all duration-300">
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium text-slate-300">
                            Active Avatars
                        </CardTitle>
                        <Cpu className="h-4 w-4 text-emerald-400" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-3xl font-bold text-white tracking-tighter">{status.active_avatars ?? "—"}</div>
                        <p className="text-xs text-slate-500 mt-1">Fleet Presence Status</p>
                    </CardContent>
                </Card>

                <Card className="border-slate-800 bg-slate-950/40 backdrop-blur-xl hover:border-blue-500/30 transition-all duration-300">
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium text-slate-300">
                            CPU Load
                        </CardTitle>
                        <Activity className="h-4 w-4 text-blue-400" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-3xl font-bold text-white tracking-tighter">{status.system_load_pct != null ? `${status.system_load_pct}%` : "N/A"}</div>
                        <p className="text-xs text-slate-500 mt-1">Host CPU, measured by the backend</p>
                    </CardContent>
                </Card>

                <Card className="border-slate-800 bg-slate-950/40 backdrop-blur-xl hover:border-purple-500/30 transition-all duration-300">
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium text-slate-300">
                            Unity Engine
                        </CardTitle>
                        <Box className="h-4 w-4 text-purple-400" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-3xl font-bold text-white tracking-tighter uppercase">{status.unity_engine ?? "—"}</div>
                        <p className="text-xs text-slate-500 mt-1">Simulation Environment</p>
                    </CardContent>
                </Card>

                <Card className="border-slate-800 bg-slate-950/40 backdrop-blur-xl hover:border-orange-500/30 transition-all duration-300">
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium text-slate-300">
                            OSC Pipeline
                        </CardTitle>
                        <GitMerge className="h-4 w-4 text-orange-400" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-3xl font-bold text-white tracking-tighter uppercase">{status.osc_pipeline}</div>
                        <p className="text-xs text-slate-500 mt-1">Real-time Telemetry Pipe</p>
                    </CardContent>
                </Card>
            </div>

            <Card className="border-slate-800 bg-slate-950/40 backdrop-blur-xl">
                <CardHeader>
                    <CardTitle className="text-white flex items-center gap-2">
                        <Shield className="h-4 w-4 text-emerald-400" />
                        OSC Bridge
                    </CardTitle>
                </CardHeader>
                <CardContent>
                    <p className="text-sm font-bold leading-none text-slate-200 font-mono tracking-wider uppercase">
                        {status.vrchat_bridge ?? "-"}
                    </p>
                    <p className="text-xs text-slate-500 mt-2">
                        Reported by the backend. "active" means the OSC sender started, not that VRChat or Unity is listening.
                    </p>
                </CardContent>
            </Card>
        </div>
    );
}
