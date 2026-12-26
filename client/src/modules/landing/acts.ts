// What everyone does on the hill, as GSAP timelines that change the poses. Each act loops on its own, and
// their lengths differ, so the whole scene does not repeat in step.
import gsap from "gsap";
import { type Arm, edge, type Name, type Pose, ROLES } from "./cast";

type Poses = Record<Name, Pose>;
export type Say = (who: Name, line: string) => void;
export type Wings = { x: number; y: number; z: number };

/** The talk between ROX and Sara. */
const TALK: [Name, string][] = [
  ["rox", "Who do we write to first?"],
  ["sara", "Five small design studios."],
  ["rox", "Good. Can I read the draft?"],
  ["sara", "It’s waiting for your OK."],
];

export function play(
  poses: Poses,
  wings: Wings,
  say: Say,
  w: number,
  h: number,
) {
  alive(poses);
  arrive(poses);
  typing(poses.karan);
  waving(poses.riya);
  talking(poses, say);
  strolling(poses.dev, w, h, 1.05, 1);
  strolling(poses.simran, w, h, 0.72, -1);
  if (Math.abs(poses.maya.x) < 20) chasing(poses.maya, wings);
}

/** Everyone breathes and blinks, each at their own pace. */
function alive(poses: Poses) {
  for (const pose of Object.values(poses)) {
    gsap.to(pose, {
      breath: Math.PI * 2,
      duration: gsap.utils.random(2.6, 3.8),
      ease: "none",
      repeat: -1,
    });
    const blink = () => {
      gsap.to(pose, {
        blink: 1,
        duration: 0.07,
        yoyo: true,
        repeat: 1,
        delay: gsap.utils.random(1.5, 5.5),
        onComplete: blink,
      });
    };
    blink();
  }
}

/** The ones who stay in one place fall out of the sky and land softly. The others walk in. */
function arrive(poses: Poses) {
  const order: Name[] = ["riya", "karan", "rox", "sara", "maya"];
  order.forEach((id, i) => {
    const pose = poses[id];
    pose.drop = 7;
    gsap
      .timeline({ delay: 0.5 + i * 0.16 })
      .to(pose, { drop: 0, duration: 0.62, ease: "power2.in" })
      .fromTo(
        pose,
        { stretch: 0.14 },
        { stretch: -0.24, duration: 0.09, ease: "power2.out" },
        ">-0.02",
      )
      .to(pose, { stretch: 0, duration: 1.1, ease: "elastic.out(1.2, 0.35)" });
  });
}

/** Karan sits with his laptop: types, stops to think, types, and is very happy with what he found. */
function typing(pose: Pose) {
  const keys = (seconds: number) => {
    const beat = 0.11;
    const repeat = Math.round(seconds / beat / 2) * 2 - 1;
    const tap = { hy: "-=0.045", duration: beat, repeat, yoyo: true };
    return gsap
      .timeline()
      .to(pose.left, tap, 0)
      .to(pose.right, tap, beat * 0.7)
      .to(pose.left, { hx: "+=0.05", duration: 0.5, repeat: 3, yoyo: true }, 0);
  };
  const lap = { ...pose.left };
  gsap
    .timeline({ repeat: -1, delay: 2.4 })
    .add(keys(3.4))
    .to(pose, { nod: -0.06, lean: 0.09, duration: 0.5, ease: "back.out(2)" })
    .to(
      pose.left,
      {
        ex: 0.42,
        ey: 0.42,
        ez: 0.24,
        hx: 0.2,
        hy: 0.52,
        hz: 0.38,
        duration: 0.5,
      },
      "<",
    )
    .to(pose, { nod: 0.1, lean: 0, duration: 0.4 }, "+=1.1")
    .to(pose.left, { ...lap, duration: 0.4 }, "<")
    .add(keys(2.6))
    .to([pose.left, pose.right], {
      ex: 0.5,
      ey: 0.68,
      ez: 0.1,
      hx: 0.5,
      hy: 1,
      hz: 0.12,
      duration: 0.34,
      ease: "back.out(2.2)",
    })
    .to(pose, { nod: -0.14, smile: 1, duration: 0.3 }, "<")
    .to(
      pose,
      { hop: 0.13, duration: 0.17, repeat: 5, yoyo: true, ease: "sine.out" },
      "<",
    )
    .to([pose.left, pose.right], { ...lap, duration: 0.45 }, "+=0.15")
    .to(pose, { nod: 0.1, smile: 0, duration: 0.4 }, "<");
}

/** Riya waves at you. */
function waving(pose: Pose) {
  const { rest } = ROLES.riya;
  gsap
    .timeline({ repeat: -1, repeatDelay: 1.5, delay: 1.9 })
    .to(pose.left, {
      ex: 0.5,
      ey: 0.74,
      ez: 0.16,
      hx: 0.46,
      hy: 1.04,
      hz: 0.2,
      duration: 0.42,
      ease: "back.out(2)",
    })
    .to(pose, { smile: 1, lean: -0.07, duration: 0.35 }, "<")
    .to(pose.left, {
      hx: 0.74,
      hy: 0.98,
      duration: 0.21,
      repeat: 9,
      yoyo: true,
      ease: "sine.inOut",
    })
    .to(
      pose,
      { hop: 0.12, duration: 0.21, repeat: 3, yoyo: true, ease: "sine.out" },
      "<",
    )
    .to(pose.left, { ...rest, duration: 0.5, ease: "power2.inOut" })
    .to(pose, { smile: 0, lean: 0, duration: 0.5 }, "<");
}

/** ROX and Sara take turns: the one who talks moves their hands, the other one nods. */
function talking(poses: Poses, say: Say) {
  const chat = gsap.timeline({ repeat: -1, delay: 3 });
  for (const [who, line] of TALK) {
    const speaker = poses[who];
    const listener = poses[who === "rox" ? "sara" : "rox"];
    const { rest } = ROLES[who];
    const open = (side: Arm): Partial<Arm> => ({
      ex: rest.ex + 0.16,
      ey: rest.ey + 0.06,
      hx: rest.hx + (side === speaker.left ? 0.34 : 0.26),
      hy: rest.hy + (side === speaker.left ? 0.26 : 0.1),
      hz: rest.hz + 0.02,
    });
    const turn = gsap.timeline();
    turn.call(() => say(who, line), [], 0);
    for (const side of [speaker.left, speaker.right]) {
      turn
        .to(side, { ...open(side), duration: 0.4, ease: "back.out(1.8)" }, 0)
        .to(side, { hy: "+=0.09", duration: 0.24, repeat: 5, yoyo: true }, 0.4)
        .to(side, { ...rest, duration: 0.45, ease: "power2.inOut" }, 2.2);
    }
    turn
      .to(
        speaker,
        { stretch: 0.035, duration: 0.16, repeat: 9, yoyo: true },
        0.1,
      )
      .to(speaker, { lean: 0.05, duration: 0.5, repeat: 3, yoyo: true }, 0)
      .to(listener, { nod: 0.13, duration: 0.24, repeat: 3, yoyo: true }, 1.4)
      .call(() => say(who, ""), [], 2.9)
      .to({}, { duration: 0.35 }, 2.9);
    chat.add(turn);
  }
  chat.to({}, { duration: 1.6 });
}

/** Walks across the hill, stops on the way to look at us, leaves, and comes back the other way. */
function strolling(
  pose: Pose,
  w: number,
  h: number,
  speed: number,
  dir: 1 | -1,
) {
  const far = edge(w, h, pose.z);
  const rest = { ...pose.right };
  const pause = pose.x;
  const go = (from: number, to: number) => {
    const seconds = Math.abs(to - from) / speed;
    return gsap
      .timeline()
      .to(pose, { walk: 1, duration: 0.25 }, 0)
      .to(pose, { x: to, duration: seconds, ease: "none" }, 0)
      .to(
        pose,
        { step: `+=${seconds * speed * 7.5}`, duration: seconds, ease: "none" },
        0,
      )
      .to(pose, { walk: 0, duration: 0.2 }, seconds - 0.2);
  };
  const look = (way: number) => ({
    face: way * 1.15,
    duration: 0.45,
    ease: "power2.inOut",
  });
  const hello = () =>
    gsap
      .timeline()
      .to(pose, { face: 0, duration: 0.45, ease: "power2.inOut" })
      .to(pose.right, {
        ex: 0.66,
        ey: 0.68,
        ez: 0.14,
        hx: 0.7,
        hy: 0.94,
        hz: 0.18,
        duration: 0.35,
        ease: "back.out(2)",
      })
      .to(pose, { smile: 1, duration: 0.2 }, "<")
      .to(pose.right, {
        hx: 0.86,
        duration: 0.18,
        repeat: 5,
        yoyo: true,
        ease: "sine.inOut",
      })
      .to(pose.right, { ...rest, duration: 0.35 })
      .to(pose, { smile: 0, duration: 0.2 }, "<");

  pose.x = -far * dir;
  pose.face = dir * 1.15;
  gsap
    .timeline({ repeat: -1, delay: 0.8 })
    .add(go(-far * dir, pause))
    .add(hello())
    .to(pose, look(dir))
    .add(go(pause, far * dir))
    .to(pose, look(-dir), "+=1.2")
    .add(go(far * dir, -far * dir))
    .to(pose, look(dir), "+=2");
}

/** Maya hops after a butterfly and never gets it. */
function chasing(pose: Pose, wings: Wings) {
  const home = pose.x;
  const reach = { ex: 0.62, ey: 0.72, ez: 0.24, hx: 0.42, hy: 1.02, hz: 0.42 };
  const rest = { ...pose.left };
  Object.assign(wings, { x: home + 0.9, y: 1.5, z: pose.z + 0.3 });
  gsap.to(wings, {
    y: "+=0.22",
    duration: 0.7,
    repeat: -1,
    yoyo: true,
    ease: "sine.inOut",
  });

  const run = gsap.timeline({ repeat: -1, delay: 2.6 });
  let from = home;
  for (const to of [home + 1.5, home + 0.5, home - 0.6, home]) {
    const way = Math.sign(to - from);
    const seconds = Math.abs(to - from) / 0.95;
    run
      .to(
        wings,
        { x: to + way * 0.75, duration: seconds, ease: "sine.inOut" },
        ">",
      )
      .to(pose, { face: way * 1.0, duration: 0.3 }, "<")
      .to(pose, { x: to, duration: seconds, ease: "sine.inOut" }, "<0.2")
      .to(pose, { walk: 1, duration: 0.2 }, "<")
      .to(
        pose,
        { step: `+=${seconds * 9}`, duration: seconds, ease: "none" },
        "<",
      )
      .to(pose, { walk: 0, duration: 0.2 })
      .to([pose.left, pose.right], {
        ...reach,
        duration: 0.25,
        ease: "back.out(2)",
      })
      .to(
        pose,
        {
          hop: 0.34,
          stretch: 0.08,
          duration: 0.24,
          repeat: 3,
          yoyo: true,
          ease: "power2.out",
        },
        "<0.05",
      )
      .to([pose.left, pose.right], { ...rest, duration: 0.35 })
      .to({}, { duration: 0.5 });
    from = to;
  }
}
