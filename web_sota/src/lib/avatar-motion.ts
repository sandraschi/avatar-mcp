/**
 * Procedural motion for the browser avatar: the idle pose, the animation clips the backend
 * lists (/api/v1/animation/clips), and the mapping from the Emotion page's expression keys
 * to VRM expression presets. Pure functions: no three.js objects, easy to reason about.
 *
 * Rotations are Euler XYZ radians on VRM *normalized* humanoid bones. In that rig the
 * avatar faces +Z, its left arm points +X, and:
 *   upperArm.z  lowers (left: negative, right: positive) / raises the arm sideways
 *   upperArm.y  swings a horizontal arm forward (left: negative, right: positive)
 *   upperArm.x  swings a lowered arm forward (negative) / back (positive)
 *   spine/chest/head.x  positive bends forward
 *   upperLeg.x  negative steps forward; lowerLeg.x positive bends the knee
 */

export type Vec3 = [number, number, number];
export type Pose = Record<string, Vec3>;

const ARM_DOWN = 1.15;

/** Relaxed standing pose with breathing and a little sway. */
export function idlePose(t: number, alive: boolean): Pose {
  const breathe = alive ? Math.sin(t * 1.6) : 0;
  const sway = alive ? Math.sin(t * 0.7) : 0;
  return {
    leftUpperArm: [0, 0, -ARM_DOWN + breathe * 0.025],
    rightUpperArm: [0, 0, ARM_DOWN - breathe * 0.025],
    leftLowerArm: [0, 0.25, 0],
    rightLowerArm: [0, -0.25, 0],
    upperChest: [breathe * 0.015, 0, 0],
    spine: [0, 0, sway * 0.02],
    neck: [
      alive ? Math.sin(t * 0.33) * 0.03 : 0,
      alive ? Math.sin(t * 0.45) * 0.08 : 0,
      0,
    ],
  };
}

const s = Math.sin;
const TAU = Math.PI * 2;

/**
 * Pose for a clip. `t` is seconds since the clip started (already scaled by speed),
 * `p` is progress 0..1 through one cycle. Bones not returned keep the idle pose.
 */
export function clipPose(clip: string, t: number, p: number): Pose {
  switch (clip) {
    case "Idle_Breathe":
      return {};
    case "Idle_LookAround":
      return {
        neck: [0.05 * s(p * TAU * 2), 0.55 * s(p * TAU), 0],
        head: [0, 0.2 * s(p * TAU), 0],
      };
    case "Wave_Friendly": {
      const w = s(t * 9) * 0.35;
      return {
        rightUpperArm: [0, 0, -1.05],
        rightLowerArm: [0, 0, -0.9 + w],
        rightHand: [0, 0, w * 0.4],
        head: [0, 0, 0.08],
      };
    }
    case "Bow_Formal": {
      const b = Math.sin(Math.min(p, 1) * Math.PI); // down and back up
      return {
        spine: [0.45 * b, 0, 0],
        chest: [0.2 * b, 0, 0],
        neck: [0.15 * b, 0, 0],
        leftUpperArm: [0, 0, -1.3],
        rightUpperArm: [0, 0, 1.3],
      };
    }
    case "Nod_Yes":
      return {
        neck: [0.25 * Math.max(0, s(p * TAU * 2)), 0, 0],
        head: [0.1 * s(p * TAU * 2), 0, 0],
      };
    case "Shake_No":
      return { neck: [0, 0.35 * s(p * TAU * 2.5), 0], head: [0.05, 0, 0] };
    case "Dance_Sway": {
      const a = s(p * TAU);
      return {
        hips: [0, 0.1 * a, 0.08 * a],
        spine: [0, 0, -0.1 * a],
        neck: [0, 0, 0.12 * a],
        leftUpperArm: [0, 0, -0.85 + 0.15 * a],
        rightUpperArm: [0, 0, 0.85 + 0.15 * a],
        leftLowerArm: [0, 0.7, 0],
        rightLowerArm: [0, -0.7, 0],
      };
    }
    case "Dance_BeatSync": {
      const beat = s(p * TAU * 8); // 8 beats per cycle
      const alt = s(p * TAU * 4);
      return {
        hips: [0, 0.15 * alt, 0],
        spine: [0.06 * Math.abs(beat), 0, 0.08 * alt],
        neck: [0.12 * Math.abs(beat), 0, 0],
        leftUpperArm: [0, 0, alt > 0 ? 0.6 * alt : -ARM_DOWN],
        rightUpperArm: [0, 0, alt < 0 ? 0.6 * alt : ARM_DOWN],
        leftLowerArm: [0, 0, alt > 0 ? 0.8 : 0],
        rightLowerArm: [0, 0, alt < 0 ? -0.8 : 0],
        leftUpperLeg: [-0.15 * Math.max(0, beat), 0, 0],
        rightUpperLeg: [-0.15 * Math.max(0, -beat), 0, 0],
      };
    }
    case "Think_HeadTilt":
      return {
        neck: [0.05, 0.1, 0.18],
        head: [0.05, 0, 0.12],
        rightUpperArm: [-0.4, 0, 1.25],
        rightLowerArm: [0, -2.2, 0],
        leftUpperArm: [-0.25, 0, -1.25],
        leftLowerArm: [0, 1.2, 0],
      };
    case "Victory_Pose": {
      const bounce = 0.08 * s(t * 10);
      return {
        leftUpperArm: [0, 0, 0.95 + bounce],
        rightUpperArm: [0, 0, -0.95 - bounce],
        leftLowerArm: [0, 0, 0.2],
        rightLowerArm: [0, 0, -0.2],
        neck: [-0.15, 0, 0],
        spine: [-0.06, 0, 0],
      };
    }
    case "Point_Forward":
      return {
        rightUpperArm: [0, 1.5, 0.12],
        rightLowerArm: [0, 0, 0],
        neck: [0, -0.1, 0],
      };
    case "Clap_Enthusiastic": {
      const c = 0.5 + 0.5 * s(t * 14); // 0 = hands apart, 1 = together
      return {
        leftUpperArm: [0, -0.85 - 0.35 * c, -0.7],
        rightUpperArm: [0, 0.85 + 0.35 * c, 0.7],
        leftLowerArm: [0, -0.9, 0],
        rightLowerArm: [0, 0.9, 0],
      };
    }
    case "Walk_Cycle":
    case "Run_Cycle": {
      const run = clip === "Run_Cycle";
      const a = s(p * TAU);
      const amp = run ? 0.75 : 0.45;
      return {
        leftUpperLeg: [-amp * a, 0, 0],
        rightUpperLeg: [amp * a, 0, 0],
        leftLowerLeg: [
          (run ? 1.1 : 0.5) * Math.max(0, -s(p * TAU - 0.6)),
          0,
          0,
        ],
        rightLowerLeg: [
          (run ? 1.1 : 0.5) * Math.max(0, s(p * TAU - 0.6)),
          0,
          0,
        ],
        leftUpperArm: [amp * 0.8 * a, 0, -(run ? 1.25 : 1.2)],
        rightUpperArm: [-amp * 0.8 * a, 0, run ? 1.25 : 1.2],
        leftLowerArm: [0, run ? 1.4 : 0.35, 0],
        rightLowerArm: [0, run ? -1.4 : -0.35, 0],
        spine: [run ? 0.15 : 0.03, 0.08 * a, 0],
      };
    }
    case "T_Pose":
      return {
        leftUpperArm: [0, 0, 0],
        rightUpperArm: [0, 0, 0],
        leftLowerArm: [0, 0, 0],
        rightLowerArm: [0, 0, 0],
        upperChest: [0, 0, 0],
        spine: [0, 0, 0],
        neck: [0, 0, 0],
      };
    case "A_Pose":
      return {
        leftUpperArm: [0, 0, -0.65],
        rightUpperArm: [0, 0, 0.65],
        leftLowerArm: [0, 0, 0],
        rightLowerArm: [0, 0, 0],
      };
    default:
      return {};
  }
}

/** Fade weight for one-shot clips: ease in over the first 15%, out over the last 15%. */
export function clipWeight(p: number, loop: boolean): number {
  if (loop) return 1;
  const edge = 0.15;
  const ease = (x: number) => x * x * (3 - 2 * x);
  if (p < edge) return ease(p / edge);
  if (p > 1 - edge) return ease(Math.max(0, (1 - p) / edge));
  return 1;
}

export function blendPose(base: Pose, over: Pose, w: number): Pose {
  const out: Pose = { ...base };
  for (const [bone, rot] of Object.entries(over)) {
    const b = base[bone] ?? [0, 0, 0];
    out[bone] = [
      b[0] + (rot[0] - b[0]) * w,
      b[1] + (rot[1] - b[1]) * w,
      b[2] + (rot[2] - b[2]) * w,
    ];
  }
  return out;
}

/** Emotion page keys -> VRM expression presets (weights per preset). */
const EMOTION_TO_VRM: Record<string, Record<string, number>> = {
  joy: { happy: 1 },
  sorrow: { sad: 1 },
  angry: { angry: 1 },
  surprised: { surprised: 1 },
  disgust: { angry: 0.45, sad: 0.35 },
  fear: { surprised: 0.6, sad: 0.5 },
  blink: { blink: 1 },
  blink_l: { blinkLeft: 1 },
  blink_r: { blinkRight: 1 },
  look_up: { lookUp: 1 },
  look_down: { lookDown: 1 },
  look_left: { lookLeft: 1 },
  look_right: { lookRight: 1 },
  mouth_a: { aa: 1 },
  mouth_i: { ih: 1 },
  mouth_u: { ou: 1 },
  mouth_e: { ee: 1 },
  mouth_o: { oh: 1 },
};

export const VRM_PRESETS = [
  "happy",
  "angry",
  "sad",
  "relaxed",
  "surprised",
  "blink",
  "blinkLeft",
  "blinkRight",
  "lookUp",
  "lookDown",
  "lookLeft",
  "lookRight",
  "aa",
  "ih",
  "ou",
  "ee",
  "oh",
] as const;

export function emotionToVrm(
  expressions: Record<string, number> | undefined,
): Record<string, number> {
  const out: Record<string, number> = {};
  for (const [key, value] of Object.entries(expressions ?? {})) {
    for (const [preset, w] of Object.entries(EMOTION_TO_VRM[key] ?? {})) {
      out[preset] = Math.min(1, Math.max(out[preset] ?? 0, value * w));
    }
  }
  return out;
}

/** Control Center bone names ("LeftUpperArm") -> VRM humanoid names ("leftUpperArm"). */
export function humanoidName(controlName: string): string {
  return controlName.charAt(0).toLowerCase() + controlName.slice(1);
}
