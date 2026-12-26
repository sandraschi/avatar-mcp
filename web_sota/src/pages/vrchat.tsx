import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { API_BASE } from "../lib/api";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Radio } from "lucide-react";

interface OscStatus {
    osc_output?: string;
}

export function VRChat() {
    const [status, setStatus] = useState<OscStatus | null>(null);
    const [offline, setOffline] = useState(false);

    useEffect(() => {
        const refresh = () =>
            fetch(API_BASE + "/api/v1/status")
                .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
                .then((d: OscStatus) => { setStatus(d); setOffline(false); })
                .catch(() => { setStatus(null); setOffline(true); });
        refresh();
        const iv = setInterval(refresh, 5000);
        return () => clearInterval(iv);
    }, []);

    const sending = status?.osc_output === "on";

    return (
        <div className="space-y-6">
            <div className="flex items-center justify-between">
                <div>
                    <h2 className="text-2xl font-bold tracking-tight text-white">VRChat OSC</h2>
                    <p className="text-slate-400">What the backend reports about its OSC output</p>
                </div>
                <Badge
                    variant="outline"
                    className={sending
                        ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-500 font-mono"
                        : "border-slate-700 bg-slate-900 text-slate-400 font-mono"}
                >
                    {offline ? "BACKEND OFFLINE" : sending ? "OSC OUTPUT ON" : "OSC OUTPUT OFF"}
                </Badge>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <Card className="border-slate-800 bg-slate-950/50">
                    <CardHeader className="pb-2">
                        <CardDescription className="text-[10px] uppercase font-bold tracking-widest text-slate-500">
                            OSC output
                        </CardDescription>
                        <CardTitle className="text-2xl font-bold text-white uppercase">
                            {status?.osc_output ?? "-"}
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div className="text-xs text-slate-400">
                            "on" means the backend can send. It does not prove VRChat is running or listening.
                        </div>
                    </CardContent>
                </Card>

                <Card className="border-slate-800 bg-slate-950/50">
                    <CardHeader className="pb-2">
                        <CardDescription className="text-[10px] uppercase font-bold tracking-widest text-slate-500">
                            Message format
                        </CardDescription>
                        <CardTitle className="text-2xl font-bold text-white">Own addresses</CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div className="text-xs text-slate-400">
                            Messages go to addresses such as /avatar/emotion/..., not to VRChat's /avatar/parameters/...,
                            so VRChat itself does not react to them yet. Nothing is read back.
                        </div>
                    </CardContent>
                </Card>
            </div>

            <Card className="border-slate-800 bg-slate-950/50">
                <CardHeader>
                    <CardTitle className="text-lg flex items-center gap-2">
                        <Radio className="h-5 w-5 text-slate-500" />
                        Not available yet
                    </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 text-sm text-slate-400">
                    <p>
                        There is no live OSC monitor, latency reading, parameter count or expression macro here:
                        the backend has no endpoint for them.
                    </p>
                    <p>
                        To send expressions and animations, use{" "}
                        <Link to="/emotion" className="text-blue-400 hover:underline">Emotion</Link>,{" "}
                        <Link to="/animation" className="text-blue-400 hover:underline">Animation</Link> or{" "}
                        <Link to="/control" className="text-blue-400 hover:underline">Control Center</Link>.
                        Forwarding results show up in{" "}
                        <Link to="/logging" className="text-blue-400 hover:underline">Logging</Link>.
                    </p>
                </CardContent>
            </Card>
        </div>
    );
}
