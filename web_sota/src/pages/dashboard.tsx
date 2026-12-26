import { useState, useEffect } from "react";
import { API_BASE } from "../lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Activity, GitMerge, Cpu } from "lucide-react";
import { Badge } from "@/components/ui/badge";

interface SystemStatus {
    active_avatars?: number;
    system_load_pct?: number;
    osc_output?: string;
}

export function Dashboard() {
    const [status, setStatus] = useState<SystemStatus>({});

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
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                <Card className="border-slate-800 bg-slate-950/40 backdrop-blur-xl hover:border-emerald-500/30 transition-all duration-300">
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium text-slate-300">
                            Active Avatars
                        </CardTitle>
                        <Cpu className="h-4 w-4 text-emerald-400" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-3xl font-bold text-white tracking-tighter">{status.active_avatars ?? "—"}</div>
                        <p className="text-xs text-slate-500 mt-1">Loaded in the backend</p>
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

                <Card className="border-slate-800 bg-slate-950/40 backdrop-blur-xl hover:border-orange-500/30 transition-all duration-300">
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium text-slate-300">
                            OSC Output
                        </CardTitle>
                        <GitMerge className="h-4 w-4 text-orange-400" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-3xl font-bold text-white tracking-tighter uppercase">{status.osc_output ?? "-"}</div>
                        <p className="text-xs text-slate-500 mt-1">Sent one way: nothing shows whether Unity or VRChat is listening</p>
                    </CardContent>
                </Card>
            </div>
        </div>
    );
}
