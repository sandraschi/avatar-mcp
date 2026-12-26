import { useEffect, useRef, useState } from "react";
import { API_BASE, BACKEND_PORT } from "../lib/api";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Download, Upload, Globe, Cpu } from "lucide-react";

const CONFIG_KEYS = ["llm_provider", "llm_model"];

function exportConfig() {
    const config = Object.fromEntries(CONFIG_KEYS.map((k) => [k, localStorage.getItem(k) ?? ""]));
    const url = URL.createObjectURL(new Blob([JSON.stringify(config, null, 2)], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "avatar-mcp-settings.json";
    a.click();
    URL.revokeObjectURL(url);
}

async function importConfig(file: File | undefined) {
    if (!file) return;
    try {
        const config = JSON.parse(await file.text());
        for (const k of CONFIG_KEYS) {
            if (typeof config[k] === "string") localStorage.setItem(k, config[k]);
        }
        window.location.reload();
    } catch {
        window.alert("That file is not a settings export (expected JSON).");
    }
}

export function Settings() {
    const importRef = useRef<HTMLInputElement>(null);

    return (
        <div className="space-y-6">
            <div className="flex items-center justify-between">
                <div>
                    <h2 className="text-2xl font-bold tracking-tight text-white">System Settings</h2>
                    <p className="text-slate-400">Environment configuration and model orchestration</p>
                </div>
                <div className="flex gap-2">
                    <input
                        ref={importRef}
                        type="file"
                        accept=".json,application/json"
                        className="hidden"
                        onChange={(e) => importConfig(e.target.files?.[0])}
                    />
                    <Button variant="outline" className="border-slate-800 bg-slate-900/50 hover:bg-slate-800 text-slate-300" onClick={() => importRef.current?.click()}>
                        <Upload className="mr-2 h-4 w-4" />
                        Import Config
                    </Button>
                    <Button variant="outline" className="border-slate-800 bg-slate-900/50 hover:bg-slate-800 text-slate-300" onClick={exportConfig}>
                        <Download className="mr-2 h-4 w-4" />
                        Export Config
                    </Button>
                </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <Card className="border-slate-800 bg-slate-950/50">
                    <CardHeader>
                        <CardTitle className="text-white flex items-center gap-2">
                            <Globe className="h-4 w-4 text-emerald-500" />
                            Network & Ports
                        </CardTitle>
                        <CardDescription className="text-slate-400">Standard SOTA port reservations</CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                        <div className="space-y-2">
                            <Label className="text-slate-400 text-[10px] uppercase font-bold">Backend API Port</Label>
                            <Input className="bg-slate-900 border-slate-800 text-slate-100" defaultValue={BACKEND_PORT} readOnly />
                        </div>
                        {API_BASE ? (
                            <p className="pt-2 text-xs text-slate-500">The installed app always uses this port.</p>
                        ) : (
                            <>
                                <div className="space-y-2">
                                    <Label className="text-slate-400 text-[10px] uppercase font-bold">Frontend Web Port</Label>
                                    <Input className="bg-slate-900 border-slate-800 text-slate-100" defaultValue="10792" readOnly />
                                </div>
                                <p className="pt-2 text-xs text-slate-500">
                                    Ports are fixed in <code>fleet-start.config.ps1</code> at the repo root; change them there and restart.
                                </p>
                            </>
                        )}
                    </CardContent>
                </Card>

                <Card className="border-slate-800 bg-slate-950/50">
                    <CardHeader>
                        <CardTitle className="text-white flex items-center gap-2">
                            <Cpu className="h-4 w-4 text-emerald-500" />
                            Local Intelligence
                        </CardTitle>
                        <CardDescription className="text-slate-400">Provider and model selection</CardDescription>
                    </CardHeader>
                    <CardContent>
                        <LLMSettings />
                    </CardContent>
                </Card>
            </div>
        </div>
    );
}

function LLMSettings() {
    const [providers, setProviders] = useState<Record<string, {name:string}[]>>({});
    const [selectedProvider, setSelectedProvider] = useState("ollama");
    const [selectedModel, setSelectedModel] = useState("");
    const [status, setStatus] = useState<"loading"|"ready"|"error">("loading");
    useEffect(() => {
        fetch(`${API_BASE}/api/llm/providers`).then(r => r.json()).then(d => {
            setProviders(d);
            const savedP = localStorage.getItem("llm_provider") || "ollama";
            const savedM = localStorage.getItem("llm_model") || "";
            setSelectedProvider(savedP);
            const models = d[savedP === "ollama" ? "ollama" : "lm_studio"] || [];
            setSelectedModel(savedM && models.some((m:{name:string}) => m.name === savedM) ? savedM : (models[0]?.name || ""));
            setStatus(models.length > 0 ? "ready" : "error");
        }).catch(() => {
            setStatus("error");
        });
    }, []);
    const save = (p:string, m:string) => { localStorage.setItem("llm_provider", p); localStorage.setItem("llm_model", m); };
    const models = providers[selectedProvider === "ollama" ? "ollama" : "lm_studio"] || [];
    return (
        <div className="space-y-3">
            <select
                className="h-9 w-full rounded-md border border-slate-800 bg-slate-900 px-3 text-sm text-slate-100"
                value={selectedProvider}
                onChange={(e) => {
                    // Save the model the list now shows, not an empty one.
                    const first = (providers[e.target.value] || [])[0]?.name || "";
                    setSelectedProvider(e.target.value);
                    setSelectedModel(first);
                    save(e.target.value, first);
                }}
            >
                <option value="ollama">Ollama</option>
                <option value="lm_studio">LM Studio</option>
            </select>
            <select
                className="h-9 w-full rounded-md border border-slate-800 bg-slate-900 px-3 text-sm text-slate-100"
                value={selectedModel}
                onChange={(e) => { setSelectedModel(e.target.value); save(selectedProvider, e.target.value); }}
            >
                {models.map((m) => <option key={m.name} value={m.name}>{m.name}</option>)}
            </select>
            {status !== "loading" && models.length === 0 && (
                <p className="text-xs text-amber-400">
                    No models found. Start {selectedProvider === "ollama" ? "Ollama" : "LM Studio"} and open this page again.
                </p>
            )}
        </div>
    );
}
