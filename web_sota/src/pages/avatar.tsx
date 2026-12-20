import { type VRM, VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";
import {
  FolderOpen,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  RotateCw,
  User,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { cn } from "@/common/utils";

// Official three-vrm sample (pixiv). Used when no local .vrm files are found.
const SAMPLE = {
  id: "__sample__",
  name: "Sample avatar (pixiv)",
  url: "https://raw.githubusercontent.com/pixiv/three-vrm/v3.5.5/packages/three-vrm/examples/models/VRM1_Constraint_Twist_Sample.vrm",
};

const EXPRESSIONS = [
  "neutral",
  "happy",
  "relaxed",
  "surprised",
  "sad",
  "angry",
] as const;
type Expression = (typeof EXPRESSIONS)[number];

interface AvatarFile {
  id: string;
  name: string;
  size: number;
  url: string;
}

interface Source {
  id: string;
  name: string;
  url: string;
}

interface ModelInfo {
  title: string;
  author: string;
  version: string;
}

function readMeta(vrm: VRM, fallback: string): ModelInfo {
  const meta = vrm.meta;
  if (meta.metaVersion === "0") {
    return {
      title: meta.title || fallback,
      author: meta.author || "unknown",
      version: "VRM 0.x",
    };
  }
  return {
    title: meta.name || fallback,
    author: (meta.authors ?? []).join(", ") || "unknown",
    version: "VRM 1.0",
  };
}

export function Avatar() {
  const mountRef = useRef<HTMLDivElement>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const vrmRef = useRef<VRM | null>(null);
  const idleRef = useRef(true);
  const expressionRef = useRef<Expression>("neutral");

  const [files, setFiles] = useState<AvatarFile[]>([]);
  const [searched, setSearched] = useState<string[]>([]);
  const [backendOk, setBackendOk] = useState<boolean | null>(null);
  const [source, setSource] = useState<Source | null>(null);
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  const [info, setInfo] = useState<ModelInfo | null>(null);
  const [idle, setIdle] = useState(true);
  const [autoRotate, setAutoRotate] = useState(false);
  const [expression, setExpression] = useState<Expression>("neutral");
  const [dragging, setDragging] = useState(false);

  // --- Scene setup (once) -------------------------------------------------
  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return;

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    mount.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    sceneRef.current = scene;

    const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50);
    camera.position.set(0, 1.35, 3.2);
    cameraRef.current = camera;

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 1.0, 0);
    controls.enableDamping = true;
    controls.minDistance = 0.6;
    controls.maxDistance = 8;
    controls.autoRotateSpeed = 1.2;
    controls.update();
    controlsRef.current = controls;

    scene.add(new THREE.HemisphereLight(0xdde6ff, 0x2a2238, 1.6));
    const key = new THREE.DirectionalLight(0xffffff, 2.2);
    key.position.set(1.5, 3, 2.5);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0x88aaff, 1.2);
    rim.position.set(-2, 2, -2.5);
    scene.add(rim);

    // Soft floor glow + grid so the avatar is grounded.
    const glow = new THREE.Mesh(
      new THREE.CircleGeometry(0.9, 64),
      new THREE.MeshBasicMaterial({
        color: 0x3b82f6,
        transparent: true,
        opacity: 0.12,
      }),
    );
    glow.rotation.x = -Math.PI / 2;
    scene.add(glow);
    const grid = new THREE.GridHelper(6, 24, 0x334155, 0x1e293b);
    (grid.material as THREE.Material).transparent = true;
    (grid.material as THREE.Material).opacity = 0.5;
    scene.add(grid);

    const resize = () => {
      const w = mount.clientWidth;
      const h = mount.clientHeight;
      renderer.setSize(w, h, false);
      renderer.domElement.style.width = "100%";
      renderer.domElement.style.height = "100%";
      camera.aspect = w / Math.max(h, 1);
      camera.updateProjectionMatrix();
    };
    const ro = new ResizeObserver(resize);
    ro.observe(mount);
    resize();

    const clock = new THREE.Clock();
    let blinkTimer = 2 + Math.random() * 3;
    let raf = 0;
    const tick = () => {
      raf = requestAnimationFrame(tick);
      const dt = Math.min(clock.getDelta(), 0.1);
      const t = clock.elapsedTime;
      const vrm = vrmRef.current;
      if (vrm) {
        const bone = (
          name: Parameters<
            NonNullable<VRM["humanoid"]>["getNormalizedBoneNode"]
          >[0],
        ) => vrm.humanoid?.getNormalizedBoneNode(name);
        const live = idleRef.current;
        // Relaxed pose instead of the T-pose, with gentle breathing and sway.
        const breathe = live ? Math.sin(t * 1.6) : 0;
        const sway = live ? Math.sin(t * 0.7) : 0;
        const lu = bone("leftUpperArm");
        const ru = bone("rightUpperArm");
        const ll = bone("leftLowerArm");
        const rl = bone("rightLowerArm");
        if (lu) lu.rotation.z = -1.15 + breathe * 0.025;
        if (ru) ru.rotation.z = 1.15 - breathe * 0.025;
        if (ll) ll.rotation.y = 0.25;
        if (rl) rl.rotation.y = -0.25;
        const chest = bone("upperChest") ?? bone("chest");
        if (chest) chest.rotation.x = breathe * 0.015;
        const spine = bone("spine");
        if (spine) spine.rotation.z = sway * 0.02;
        const neck = bone("neck");
        if (neck) {
          neck.rotation.y = live ? Math.sin(t * 0.45) * 0.08 : 0;
          neck.rotation.x = live ? Math.sin(t * 0.33) * 0.03 : 0;
        }

        const em = vrm.expressionManager;
        if (em) {
          for (const e of EXPRESSIONS)
            if (e !== "neutral")
              em.setValue(e, e === expressionRef.current ? 1 : 0);
          // Blink every few seconds (skip while an expression closes the eyes anyway).
          let blink = 0;
          if (
            live &&
            expressionRef.current !== "happy" &&
            expressionRef.current !== "relaxed"
          ) {
            blinkTimer -= dt;
            if (blinkTimer < 0.15)
              blink = Math.sin(
                ((0.15 - Math.max(blinkTimer, 0)) / 0.15) * Math.PI,
              );
            if (blinkTimer <= 0) blinkTimer = 2 + Math.random() * 4;
          }
          em.setValue("blink", blink);
        }
        vrm.update(dt);
      }
      controls.update();
      renderer.render(scene, camera);
    };
    tick();

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      controls.dispose();
      if (vrmRef.current) {
        scene.remove(vrmRef.current.scene);
        VRMUtils.deepDispose(vrmRef.current.scene);
        vrmRef.current = null;
      }
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, []);

  useEffect(() => {
    idleRef.current = idle;
  }, [idle]);
  useEffect(() => {
    expressionRef.current = expression;
  }, [expression]);
  useEffect(() => {
    if (controlsRef.current) controlsRef.current.autoRotate = autoRotate;
  }, [autoRotate]);

  // --- Discover local .vrm files from the backend --------------------------
  const refreshFiles = useCallback(async () => {
    try {
      const res = await fetch("/api/v1/avatars/files");
      if (!res.ok) throw new Error(String(res.status));
      const data = await res.json();
      setFiles(data.files ?? []);
      setSearched(data.searched ?? []);
      setBackendOk(true);
      return (data.files ?? []) as AvatarFile[];
    } catch {
      setBackendOk(false);
      setFiles([]);
      return [];
    }
  }, []);

  useEffect(() => {
    refreshFiles().then((list) => {
      setSource(
        (cur) =>
          cur ??
          (list.length
            ? { id: list[0].id, name: list[0].name, url: list[0].url }
            : SAMPLE),
      );
    });
  }, [refreshFiles]);

  // --- Load the selected model ------------------------------------------------
  useEffect(() => {
    const scene = sceneRef.current;
    if (!source || !scene) return;
    let cancelled = false;
    setLoading(true);
    setProgress(0);
    setError("");

    const loader = new GLTFLoader();
    loader.register((parser) => new VRMLoaderPlugin(parser));
    loader.load(
      source.url,
      (gltf) => {
        const vrm: VRM | undefined = gltf.userData.vrm;
        if (cancelled) {
          if (vrm) VRMUtils.deepDispose(vrm.scene);
          return;
        }
        if (!vrm) {
          setError("That file has no VRM data (plain glTF?).");
          setLoading(false);
          return;
        }
        VRMUtils.removeUnnecessaryVertices(gltf.scene);
        VRMUtils.combineSkeletons(gltf.scene);
        VRMUtils.rotateVRM0(vrm);
        vrm.scene.traverse((o) => {
          o.frustumCulled = false;
        });
        if (vrmRef.current) {
          scene.remove(vrmRef.current.scene);
          VRMUtils.deepDispose(vrmRef.current.scene);
        }
        scene.add(vrm.scene);
        vrmRef.current = vrm;
        if (vrm.lookAt && cameraRef.current)
          vrm.lookAt.target = cameraRef.current;

        // Frame the whole body: aim at mid-height, back off far enough to fit head to feet.
        const head = vrm.humanoid?.getNormalizedBoneNode("head");
        const headY = head ? head.getWorldPosition(new THREE.Vector3()).y : 1.4;
        const controls = controlsRef.current;
        const camera = cameraRef.current;
        if (controls && camera) {
          controls.target.set(0, headY * 0.56, 0);
          camera.position.set(0, headY * 0.68, headY * 2.75);
          controls.update();
        }
        setInfo(readMeta(vrm, source.name));
        setLoading(false);
        if (source.url.startsWith("blob:")) URL.revokeObjectURL(source.url);
      },
      (ev) => {
        if (ev.total) setProgress(Math.round((ev.loaded / ev.total) * 100));
      },
      (err) => {
        if (cancelled) return;
        console.error(err);
        setError(
          source.id === SAMPLE.id
            ? "Couldn't download the sample avatar (offline?). Drop a .vrm file here instead."
            : `Couldn't load ${source.name}.`,
        );
        setLoading(false);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [source]);

  const openFile = (file: File | undefined) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".vrm")) {
      setError("Please choose a .vrm file.");
      return;
    }
    setSource({
      id: `local:${file.name}:${file.lastModified}`,
      name: file.name.replace(/\.vrm$/i, ""),
      url: URL.createObjectURL(file),
    });
  };

  const sources: Source[] = [
    ...files.map((f) => ({ id: f.id, name: f.name, url: f.url })),
    SAMPLE,
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">
            Avatar
          </h1>
          <p className="text-sm text-slate-400">
            Drag to orbit · scroll to zoom · drop a .vrm file anywhere on the
            stage
          </p>
        </div>
        <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-500">
          <FolderOpen className="h-4 w-4" />
          Open .vrm…
          <input
            type="file"
            accept=".vrm"
            className="hidden"
            onChange={(e) => openFile(e.target.files?.[0])}
          />
        </label>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_280px]">
        {/* Stage */}
        {/* biome-ignore lint/a11y/noStaticElementInteractions: drop target; "Open .vrm" is the accessible path */}
        <div
          className={cn(
            "relative h-[calc(100vh-14rem)] min-h-[420px] overflow-hidden rounded-2xl border bg-gradient-to-b from-slate-900 via-slate-950 to-[#0b0a14]",
            dragging
              ? "border-blue-500 ring-2 ring-blue-500/40"
              : "border-slate-800",
          )}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            openFile(e.dataTransfer.files?.[0]);
          }}
        >
          <div
            ref={mountRef}
            className="absolute inset-0"
            data-testid="avatar-stage"
          />
          {loading && (
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center gap-2 text-slate-300">
              <Loader2 className="h-8 w-8 animate-spin text-blue-400" />
              <span className="text-sm">
                Loading {source?.name}… {progress > 0 && `${progress}%`}
              </span>
            </div>
          )}
          {error && !loading && (
            <div className="absolute inset-x-4 bottom-4 rounded-lg border border-red-900/60 bg-red-950/80 px-3 py-2 text-sm text-red-200">
              {error}
            </div>
          )}
          {info && !loading && (
            <div className="pointer-events-none absolute left-4 top-4 rounded-lg bg-slate-950/70 px-3 py-2 text-xs text-slate-300 backdrop-blur">
              <div className="font-semibold text-slate-100">{info.title}</div>
              <div>
                {info.version} · by {info.author}
              </div>
            </div>
          )}
        </div>

        {/* Controls */}
        <div className="space-y-4">
          <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-3">
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-200">Models</h2>
              <button
                type="button"
                onClick={() => refreshFiles()}
                className="text-slate-500 hover:text-slate-300"
                title="Rescan model folders"
              >
                <RefreshCw className="h-4 w-4" />
              </button>
            </div>
            <div className="max-h-64 space-y-1 overflow-y-auto">
              {sources.map((s) => (
                <button
                  type="button"
                  key={s.id}
                  onClick={() => setSource(s)}
                  className={cn(
                    "flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm transition-colors",
                    source?.id === s.id
                      ? "bg-blue-600/20 text-blue-200"
                      : "text-slate-400 hover:bg-slate-800 hover:text-slate-200",
                  )}
                >
                  <User className="h-4 w-4 shrink-0" />
                  <span className="truncate">{s.name}</span>
                </button>
              ))}
            </div>
            {backendOk === false && (
              <p className="mt-2 text-xs text-amber-400/90">
                Backend not reachable on :10793, so only the sample and dropped
                files are available.
              </p>
            )}
            {backendOk && files.length === 0 && (
              <p className="mt-2 text-xs text-slate-500">
                No .vrm files found. Put some in:
                {searched.slice(0, 3).map((d) => (
                  <code
                    key={d}
                    className="mt-1 block truncate text-[11px] text-slate-400"
                    title={d}
                  >
                    {d}
                  </code>
                ))}
              </p>
            )}
          </section>

          <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-3">
            <h2 className="mb-2 text-sm font-semibold text-slate-200">
              Expression
            </h2>
            <div className="grid grid-cols-3 gap-1.5">
              {EXPRESSIONS.map((e) => (
                <button
                  type="button"
                  key={e}
                  onClick={() => setExpression(e)}
                  className={cn(
                    "rounded-md px-2 py-1.5 text-xs capitalize transition-colors",
                    expression === e
                      ? "bg-blue-600 text-white"
                      : "bg-slate-800 text-slate-300 hover:bg-slate-700",
                  )}
                >
                  {e}
                </button>
              ))}
            </div>
          </section>

          <section className="space-y-1.5 rounded-xl border border-slate-800 bg-slate-900/50 p-3">
            <button
              type="button"
              onClick={() => setIdle(!idle)}
              className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-sm text-slate-300 hover:bg-slate-800"
            >
              {idle ? (
                <Pause className="h-4 w-4" />
              ) : (
                <Play className="h-4 w-4" />
              )}
              {idle ? "Pause idle motion" : "Resume idle motion"}
            </button>
            <button
              type="button"
              onClick={() => setAutoRotate(!autoRotate)}
              className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-sm text-slate-300 hover:bg-slate-800"
            >
              <RotateCw
                className={cn("h-4 w-4", autoRotate && "text-blue-400")}
              />
              {autoRotate ? "Stop turntable" : "Turntable"}
            </button>
          </section>
        </div>
      </div>
    </div>
  );
}
