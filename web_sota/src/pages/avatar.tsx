import {
  type VRM,
  type VRMHumanBoneName,
  VRMLoaderPlugin,
  VRMUtils,
} from "@pixiv/three-vrm";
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
import { BACKEND_PORT } from "@/lib/api";
import {
  blendPose,
  clipPose,
  clipWeight,
  emotionToVrm,
  humanoidName,
  idlePose,
  VRM_PRESETS,
} from "@/lib/avatar-motion";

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

/** Shape of GET /api/v1/avatar/live. */
interface LiveState {
  emotion: {
    expressions: Record<string, number>;
    auto_blink: boolean;
    auto_eye_movement: boolean;
  };
  playback: {
    current_clip: string | null;
    playing: boolean;
    progress: number;
    speed: number;
    loop: boolean;
    play_id: number;
    duration_sec: number;
  };
  bones: Record<string, { x: number; y: number; z: number }>;
  speech: { id: number; text: string; rate: number; pitch: number } | null;
}

/** Local copy of the clip being performed, advanced every frame. */
interface LocalPlayback {
  clip: string | null;
  playId: number;
  start: number;
  duration: number;
  speed: number;
  loop: boolean;
  active: boolean;
}

const QUICK_CLIPS = [
  ["Wave", "Wave_Friendly", 2.1, false],
  ["Bow", "Bow_Formal", 2.8, false],
  ["Nod", "Nod_Yes", 1.6, false],
  ["Think", "Think_HeadTilt", 3.2, false],
  ["Victory", "Victory_Pose", 2.0, false],
  ["Dance", "Dance_Sway", 4.0, true],
] as const;

// Avatar-page expression buttons -> Emotion page keys (relaxed has no emotion key: local only).
const EXPRESSION_TO_EMOTION: Partial<Record<string, string>> = {
  happy: "joy",
  sad: "sorrow",
  angry: "angry",
  surprised: "surprised",
};

const REPORT_BONES: VRMHumanBoneName[] = [
  "hips",
  "spine",
  "chest",
  "upperChest",
  "neck",
  "head",
  "leftUpperArm",
  "leftLowerArm",
  "leftHand",
  "rightUpperArm",
  "rightLowerArm",
  "rightHand",
  "leftUpperLeg",
  "leftLowerLeg",
  "rightUpperLeg",
  "rightLowerLeg",
];

const now = () => performance.now() / 1000;
const DEG = Math.PI / 180;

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

/** Static numbers about a loaded model, for the Visualizer page. */
function modelStats(vrm: VRM, meta: ModelInfo) {
  let meshes = 0;
  let polys = 0;
  let bytes = 0;
  const textures = new Set<THREE.Texture>();
  vrm.scene.traverse((o) => {
    const mesh = o as THREE.Mesh;
    if (!mesh.isMesh) return;
    meshes += 1;
    const g = mesh.geometry;
    polys +=
      (g.index ? g.index.count : (g.attributes.position?.count ?? 0)) / 3;
    for (const attr of Object.values(g.attributes))
      bytes += (attr as THREE.BufferAttribute).array.byteLength;
    const materials = Array.isArray(mesh.material)
      ? mesh.material
      : [mesh.material];
    for (const mat of materials) {
      // MToon (toon shader) materials keep their textures in shader uniforms.
      const uniforms = (mat as THREE.ShaderMaterial).uniforms ?? {};
      const candidates = [
        ...Object.values(mat),
        ...Object.values(uniforms).map((u) => u?.value),
      ];
      for (const v of candidates)
        if (v instanceof THREE.Texture) textures.add(v);
    }
  });
  for (const tex of textures) {
    const img = tex.image as { width?: number; height?: number } | undefined;
    if (img?.width && img.height) bytes += img.width * img.height * 4 * 1.33; // RGBA + mipmaps
  }
  return {
    model_name: meta.title,
    version: meta.version.replace("VRM ", ""),
    bone_count: Object.keys(vrm.humanoid?.humanBones ?? {}).length,
    mesh_count: meshes,
    blend_shape_count: vrm.expressionManager?.expressions.length ?? 0,
    vram_mb: Math.round(bytes / 1048576),
    poly_count: Math.round(polys),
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
  const liveRef = useRef<LiveState | null>(null);
  const playRef = useRef<LocalPlayback>({
    clip: null,
    playId: -1,
    start: 0,
    duration: 1,
    speed: 1,
    loop: false,
    active: false,
  });
  const speakingRef = useRef(false);
  const backendOnlineRef = useRef(false);
  const lastSpeechRef = useRef<number | null | undefined>(undefined);
  const statsRef = useRef({
    fps: 0,
    frame: 0,
    values: {} as Record<string, number>,
  });
  const modelStatsRef = useRef<Record<string, unknown> | null>(null);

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
  const [activeClip, setActiveClip] = useState<string | null>(null);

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

    let last = now();
    let blinkTimer = 2 + Math.random() * 3;
    let fpsFrames = 0;
    let fpsSince = last;
    const touched = new Set<string>();
    let raf = 0;
    const tick = () => {
      raf = requestAnimationFrame(tick);
      const t = now();
      const dt = Math.min(t - last, 0.1);
      last = t;
      const stats = statsRef.current;
      stats.frame += 1;
      fpsFrames += 1;
      if (t - fpsSince >= 1) {
        stats.fps = Math.round(fpsFrames / (t - fpsSince));
        fpsFrames = 0;
        fpsSince = t;
      }

      const vrm = vrmRef.current;
      if (vrm) {
        const live = liveRef.current;
        const alive = idleRef.current;

        // 1. Pose: idle, blended with the current clip, plus manual bone offsets.
        let pose = idlePose(t, alive);
        const pb = playRef.current;
        if (pb.clip && pb.active) {
          const elapsed = (t - pb.start) * pb.speed;
          let p = elapsed / pb.duration;
          if (!pb.loop && p >= 1) {
            pb.active = false;
            p = 1;
          }
          const cyc = pb.loop ? p % 1 : Math.min(p, 1);
          pose = blendPose(
            pose,
            clipPose(pb.clip, elapsed, cyc),
            clipWeight(cyc, pb.loop),
          );
        }
        for (const [name, r] of Object.entries(live?.bones ?? {})) {
          const key = humanoidName(name);
          const b = pose[key] ?? [0, 0, 0];
          pose[key] = [b[0] + r.x * DEG, b[1] + r.y * DEG, b[2] + r.z * DEG];
        }
        const node = (name: string) =>
          vrm.humanoid?.getNormalizedBoneNode(name as VRMHumanBoneName);
        for (const name of touched)
          if (!(name in pose)) node(name)?.rotation.set(0, 0, 0);
        for (const [name, r] of Object.entries(pose)) {
          const n = node(name);
          if (n) {
            n.rotation.set(r[0], r[1], r[2]);
            touched.add(name);
          }
        }

        // 2. Expressions: Emotion page state + this page's buttons + talking + blinking.
        const em = vrm.expressionManager;
        if (em) {
          const remote = emotionToVrm(live?.emotion.expressions);
          const values: Record<string, number> = {};
          for (const preset of VRM_PRESETS)
            values[preset] = remote[preset] ?? 0;
          // With the backend online, mapped buttons go through the shared Emotion state instead.
          const local = expressionRef.current;
          if (
            local !== "neutral" &&
            (!backendOnlineRef.current || !EXPRESSION_TO_EMOTION[local])
          )
            values[local] = 1;
          if (speakingRef.current) {
            values.aa = Math.max(
              values.aa,
              0.25 +
                0.45 *
                  Math.abs(Math.sin(t * 13)) *
                  (0.6 + 0.4 * Math.sin(t * 5.3)),
            );
            values.oh = Math.max(values.oh, 0.3 * Math.abs(Math.sin(t * 7.1)));
          }
          let blink = 0;
          const eyesClosed = values.happy > 0.5 || values.relaxed > 0.5;
          if (alive && (live?.emotion.auto_blink ?? true) && !eyesClosed) {
            blinkTimer -= dt;
            if (blinkTimer < 0.15)
              blink = Math.sin(
                ((0.15 - Math.max(blinkTimer, 0)) / 0.15) * Math.PI,
              );
            if (blinkTimer <= 0) blinkTimer = 2 + Math.random() * 4;
          }
          values.blink = Math.max(values.blink, blink);
          for (const [k, v] of Object.entries(values)) em.setValue(k, v);
          stats.values = values;
        }
        if (vrm.lookAt && cameraRef.current) {
          vrm.lookAt.target =
            (live?.emotion.auto_eye_movement ?? true)
              ? cameraRef.current
              : null;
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
  useEffect(() => {
    backendOnlineRef.current = backendOk === true;
  }, [backendOk]);

  // --- Follow the shared state the other pages change (Emotion, Animation, Control, Audio) ---
  useEffect(() => {
    if (!backendOk) return;
    let stopped = false;

    const syncPlayback = (pb: LiveState["playback"]) => {
      const cur = playRef.current;
      if (pb.play_id !== cur.playId) {
        cur.playId = pb.play_id;
        if (pb.current_clip && pb.playing) {
          const duration = pb.duration_sec || 1;
          Object.assign(cur, {
            clip: pb.current_clip,
            duration,
            speed: pb.speed,
            loop: pb.loop,
            active: true,
            start: now() - (pb.progress * duration) / pb.speed,
          });
        }
      } else if (!pb.playing) {
        cur.active = false;
      }
      if (pb.speed !== cur.speed && cur.active) {
        // Keep the current position when the speed changes.
        const elapsed = (now() - cur.start) * cur.speed;
        cur.start = now() - elapsed / pb.speed;
      }
      cur.speed = pb.speed;
      cur.loop = pb.loop;
      setActiveClip(cur.active ? cur.clip : null);
    };

    const speak = (text: string, rate: number, pitch: number) => {
      speakingRef.current = true;
      const estimateMs = Math.max(1000, (65 * text.length) / (rate || 1));
      let finished = false;
      const finish = () => {
        if (!finished) {
          finished = true;
          speakingRef.current = false;
        }
      };
      const synth = window.speechSynthesis;
      if (!synth) {
        setTimeout(finish, estimateMs);
        return;
      }
      synth.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.rate = Math.min(2, Math.max(0.5, rate || 1));
      utterance.pitch = Math.min(2, Math.max(0, pitch || 1));
      const startedAt = now();
      // With no voice installed (embedded browsers), "end" fires at once without any sound:
      // an end far too early to have been spoken still gets the estimated mouth movement.
      utterance.onend = () => {
        const elapsedMs = (now() - startedAt) * 1000;
        if (elapsedMs < estimateMs * 0.3) setTimeout(finish, estimateMs - elapsedMs);
        else finish();
      };
      // Browsers can refuse speech before the first click on the page: still move the mouth.
      utterance.onerror = () => setTimeout(finish, estimateMs);
      synth.speak(utterance);
      setTimeout(finish, estimateMs * 2 + 2000);
    };

    const handleSpeech = (sp: LiveState["speech"]) => {
      const id = sp?.id ?? null;
      if (lastSpeechRef.current === undefined) {
        lastSpeechRef.current = id; // don't replay old speech when the page opens
        return;
      }
      if (!sp || id === lastSpeechRef.current) return;
      lastSpeechRef.current = id;
      speak(sp.text, sp.rate, sp.pitch);
    };

    const poll = async () => {
      try {
        const res = await fetch("/api/v1/avatar/live");
        if (!res.ok || stopped) return;
        const live: LiveState = await res.json();
        liveRef.current = live;
        syncPlayback(live.playback);
        handleSpeech(live.speech);
      } catch {
        // Backend went away: keep the last state.
      }
    };
    poll();
    const iv = setInterval(poll, 250);
    return () => {
      stopped = true;
      clearInterval(iv);
    };
  }, [backendOk]);

  // --- Report live bones/expressions for the Visualizer page ---
  useEffect(() => {
    if (!backendOk) return;
    const iv = setInterval(() => {
      const vrm = vrmRef.current;
      const model = modelStatsRef.current;
      if (!vrm || !model) return;
      const bones = REPORT_BONES.flatMap((name) => {
        const n = vrm.humanoid?.getNormalizedBoneNode(name);
        if (!n) return [];
        const r = (v: number) => Math.round((v / DEG) * 10) / 10;
        return [
          {
            name,
            rotation: {
              x: r(n.rotation.x),
              y: r(n.rotation.y),
              z: r(n.rotation.z),
            },
            position: { x: n.position.x, y: n.position.y, z: n.position.z },
          },
        ];
      });
      const { fps, frame, values } = statsRef.current;
      const blend_shapes = Object.entries(values).map(([name, value]) => ({
        name,
        value: Math.round(value * 1000) / 1000,
      }));
      fetch("/api/v1/visualizer/report", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ vrm: model, bones, blend_shapes, fps, frame }),
      }).catch(() => {});
    }, 1000);
    return () => clearInterval(iv);
  }, [backendOk]);

  const callTool = (name: string, args: Record<string, unknown>) =>
    fetch("/api/v1/call", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, arguments: args }),
    }).catch(() => {});

  const chooseExpression = (e: Expression) => {
    setExpression(e);
    if (!backendOk) return;
    if (e === "neutral") {
      fetch("/api/v1/emotion/reset", { method: "POST" }).catch(() => {});
      return;
    }
    const key = EXPRESSION_TO_EMOTION[e];
    if (key)
      callTool("emotion_manager", {
        operation: "apply_personality",
        preset: key,
      });
  };

  const playClip = (clip: string, duration: number, loop: boolean) => {
    // Start right away; with the backend online the next poll re-syncs with the shared state.
    Object.assign(playRef.current, {
      clip,
      duration,
      speed: 1,
      loop,
      active: true,
      start: now(),
    });
    setActiveClip(clip);
    if (backendOk) callTool("animation_manager", { operation: "play", clip });
    else if (!loop)
      setTimeout(
        () => setActiveClip((c) => (c === clip ? null : c)),
        duration * 1000,
      );
  };

  const stopClip = () => {
    playRef.current.active = false;
    setActiveClip(null);
    if (backendOk) callTool("animation_manager", { operation: "stop" });
  };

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
        const meta = readMeta(vrm, source.name);
        setInfo(meta);
        modelStatsRef.current = modelStats(vrm, meta);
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
                Backend not reachable on :{BACKEND_PORT}, so only the sample and dropped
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
                  onClick={() => chooseExpression(e)}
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

          <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-3">
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-200">
                Animation
              </h2>
              {activeClip && (
                <button
                  type="button"
                  onClick={stopClip}
                  className="text-xs text-slate-400 hover:text-slate-200"
                >
                  Stop
                </button>
              )}
            </div>
            <div className="grid grid-cols-3 gap-1.5">
              {QUICK_CLIPS.map(([label, clip, duration, loop]) => (
                <button
                  type="button"
                  key={clip}
                  onClick={() => playClip(clip, duration, loop)}
                  className={cn(
                    "rounded-md px-2 py-1.5 text-xs transition-colors",
                    activeClip === clip
                      ? "bg-blue-600 text-white"
                      : "bg-slate-800 text-slate-300 hover:bg-slate-700",
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
            {activeClip && !QUICK_CLIPS.some(([, c]) => c === activeClip) && (
              <p className="mt-2 text-xs text-blue-300">
                Playing {activeClip.replace(/_/g, " ")}
              </p>
            )}
            {backendOk && (
              <p className="mt-2 text-xs text-slate-500">
                Synced with the Emotion, Animation, Control Center and Audio
                pages.
              </p>
            )}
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
