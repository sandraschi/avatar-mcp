import { useState, useEffect } from "react";
import { API_BASE } from "../lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Repeat, Info } from "lucide-react";

interface Loop {
    id: string;
    name: string;
    description: string;
    tools: string[];
    status: string;
}

export function Loops() {
    const [loops, setLoops] = useState<Loop[]>([]);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
        fetch(API_BASE + "/api/v1/intelligence/loops")
            .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
            .then((d) => { setLoops(d?.loops ?? []); setFailed(false); })
            .catch(() => { setLoops([]); setFailed(true); });
    }, []);

    return (
        <div className="space-y-6">
            <div>
                <h2 className="text-3xl font-bold bg-gradient-to-r from-orange-400 to-red-500 bg-clip-text text-transparent">
                    Agent Loops
                </h2>
                <p className="text-slate-400">Planned tool chains. Nothing on this page runs yet.</p>
            </div>

            <Card className="border-amber-900/50 bg-amber-950/20">
                <CardContent className="pt-6 text-amber-400 text-sm">
                    These loops are designs only. The backend has no loop runner, so there is no button to start one.
                    The tools they name can be run one at a time from the Tools Hub.
                </CardContent>
            </Card>

            {failed && (
                <Card className="border-slate-800 bg-slate-950/50">
                    <CardContent className="py-8 text-center text-slate-500 text-sm">
                        Could not load the loop list. Is the backend running?
                    </CardContent>
                </Card>
            )}

            <div className="grid gap-6">
                {loops.map((loop) => (
                    <Card key={loop.id} className="border-slate-800 bg-slate-950/40 backdrop-blur-xl">
                        <CardHeader className="flex flex-row items-center justify-between">
                            <div className="flex items-center gap-3">
                                <div className="p-2 rounded-lg bg-slate-800 text-slate-400">
                                    <Repeat className="h-5 w-5" />
                                </div>
                                <div>
                                    <CardTitle className="text-lg text-white">{loop.name}</CardTitle>
                                    <p className="text-xs text-slate-500">{loop.description}</p>
                                </div>
                            </div>
                            <Badge variant="outline" className="border-slate-700 text-slate-400">
                                {loop.status.toUpperCase()}
                            </Badge>
                        </CardHeader>
                        <CardContent>
                            <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-2 flex items-center gap-1">
                                <Info className="h-3 w-3" /> Tool Chain
                            </div>
                            <div className="flex flex-wrap gap-2">
                                {loop.tools.map((tool, idx) => (
                                    <div key={tool} className="flex items-center">
                                        <Badge variant="secondary" className="bg-slate-900 border-slate-800 text-slate-300 font-mono text-[10px]">
                                            {tool}
                                        </Badge>
                                        {idx < loop.tools.length - 1 && (
                                            <div className="mx-2 h-px w-4 bg-slate-800" />
                                        )}
                                    </div>
                                ))}
                            </div>
                        </CardContent>
                    </Card>
                ))}
            </div>
        </div>
    );
}
