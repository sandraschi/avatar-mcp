import { useState, useEffect } from "react";
import { API_BASE } from "../lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Cpu, Network, Bot } from "lucide-react";

interface TrifectaData {
    openfang: {
        status: string;
        telemetry: string | null;
        latency_ms: number | null;
    };
    avatarmcp_connectors: {
        status: string;
        active_portmanteaus: number;
        api_proxy: string;
    };
    blackfang_agents: {
        status: string;
        connected_agents: number;
        current_loop: string | null;
    };
}

const label = (status: string) => status.replace(/_/g, " ");

export function Intelligence() {
    const [data, setData] = useState<TrifectaData | null>(null);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
        fetch(API_BASE + "/api/v1/intelligence/trifecta")
            .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
            .then((d) => (d?.avatarmcp_connectors ? setData(d) : setFailed(true)))
            .catch(() => setFailed(true));
    }, []);

    if (failed) return <div className="p-8 text-slate-500 font-mono">Could not load status. Is the backend running?</div>;
    if (!data) return <div className="p-8 text-slate-500 font-mono">Loading...</div>;

    return (
        <div className="space-y-6">
            <div>
                <h2 className="text-3xl font-bold bg-gradient-to-r from-blue-400 via-indigo-500 to-purple-600 bg-clip-text text-transparent">
                    Intelligence Hub
                </h2>
                <p className="text-slate-400">OpenFang, Avatar-MCP and BlackFang: what this server can actually see</p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                <Card className="border-slate-800 bg-slate-950/40 backdrop-blur-xl">
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium text-blue-400">OpenFang (Robotics)</CardTitle>
                        <Cpu className="h-4 w-4 text-blue-400" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-2xl font-bold text-white capitalize">{label(data.openfang.status)}</div>
                        <p className="text-xs text-slate-500 mt-1">
                            {data.openfang.latency_ms != null
                                ? `Latency: ${data.openfang.latency_ms}ms`
                                : "This server has no link to OpenFang, so there is no telemetry."}
                        </p>
                    </CardContent>
                </Card>

                <Card className="border-slate-800 bg-slate-950/40 backdrop-blur-xl">
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium text-emerald-400">Avatar-MCP (Tools)</CardTitle>
                        <Network className="h-4 w-4 text-emerald-400" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-2xl font-bold text-white">{data.avatarmcp_connectors.active_portmanteaus} tools</div>
                        <p className="text-xs text-slate-500 mt-1">
                            Registered on this server right now ({label(data.avatarmcp_connectors.status)}).
                        </p>
                    </CardContent>
                </Card>

                <Card className="border-slate-800 bg-slate-950/40 backdrop-blur-xl">
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium text-purple-400">BlackFang (Agents)</CardTitle>
                        <Bot className="h-4 w-4 text-purple-400" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-2xl font-bold text-white capitalize">{label(data.blackfang_agents.status)}</div>
                        <p className="text-xs text-slate-500 mt-1">
                            {data.blackfang_agents.connected_agents > 0
                                ? `${data.blackfang_agents.connected_agents} agents connected`
                                : "This server has no link to BlackFang, so no agents are counted."}
                        </p>
                    </CardContent>
                </Card>
            </div>
        </div>
    );
}
