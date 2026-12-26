"use client";

// The landing page: one screen. The sky, the clouds and the blurred flowers are pictures that GSAP moves;
// the hill and the agents are drawn by Meadow.tsx.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { SplitText } from "gsap/SplitText";
import { Play } from "lucide-react";
import dynamic from "next/dynamic";
import Image from "next/image";
import { useCallback, useRef, useState } from "react";
import { DemoDialog } from "./DemoDialog";
import styles from "./hero.module.css";

gsap.registerPlugin(useGSAP, SplitText);

const Meadow = dynamic(() => import("./Meadow"), { ssr: false });
const GITHUB = "https://github.com/ronitrai27/Company_Of_AI";

export default function Hero() {
  const root = useRef<HTMLElement>(null);
  const [alive, setAlive] = useState(false); // the 3D hill has replaced the still picture
  const [demo, setDemo] = useState(false);
  const ready = useCallback(() => setAlive(true), []);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const title = SplitText.create("h1", {
          type: "lines,words",
          mask: "lines",
        });
        gsap.set("[data-words]", { visibility: "visible" });

        gsap
          .timeline({ defaults: { ease: "power3.out" } })
          .from("[data-land]", { yPercent: 38, duration: 1.7 }, 0)
          .from(
            "[data-front]",
            { yPercent: 70, duration: 2, stagger: 0.12 },
            0.15,
          )
          .from(
            "[data-cloud='left']",
            { xPercent: -70, autoAlpha: 0, duration: 2.4 },
            0,
          )
          .from(
            "[data-cloud='right']",
            { xPercent: 70, autoAlpha: 0, duration: 2.4 },
            0,
          )
          .from(
            "[data-cloud='low']",
            { yPercent: 60, autoAlpha: 0, duration: 2.4 },
            0.2,
          )
          .from(
            title.words,
            {
              yPercent: 115,
              rotate: 5,
              duration: 1.1,
              stagger: 0.07,
              ease: "power4.out",
            },
            0.35,
          )
          .from(
            "[data-rise]",
            { y: 26, autoAlpha: 0, duration: 0.9, stagger: 0.09 },
            0.85,
          );

        // clouds drift, and the flowers near the camera bend in the wind
        for (const [name, x, seconds] of [
          ["left", 5, 26],
          ["right", -6, 32],
          ["low", 9, 44],
        ] as const)
          gsap.to(`[data-cloud='${name}'] img`, {
            xPercent: x,
            duration: seconds,
            ease: "sine.inOut",
            repeat: -1,
            yoyo: true,
          });
        gsap.utils
          .toArray<HTMLElement>("[data-front] img")
          .forEach((img, i) => {
            gsap.fromTo(
              img,
              { rotate: -0.9, skewX: -0.7 },
              {
                rotate: 0.9,
                skewX: 0.9,
                duration: 3.1 + i * 0.7,
                ease: "sine.inOut",
                repeat: -1,
                yoyo: true,
              },
            );
          });
        return () => title.revert();
      });

      // near things follow the mouse more than far things
      mm.add(
        "(prefers-reduced-motion: no-preference) and (hover: hover)",
        () => {
          const layers = gsap.utils
            .toArray<HTMLElement>("[data-depth]")
            .map((el) => ({
              depth: Number(el.dataset.depth),
              x: gsap.quickTo(el, "x", { duration: 1.1, ease: "power3" }),
              y: gsap.quickTo(el, "y", { duration: 1.1, ease: "power3" }),
            }));
          const move = (e: PointerEvent) => {
            const x = e.clientX / window.innerWidth - 0.5;
            const y = e.clientY / window.innerHeight - 0.5;
            for (const layer of layers) {
              layer.x(-x * layer.depth);
              layer.y(-y * layer.depth * 0.5);
            }
          };
          window.addEventListener("pointermove", move);
          return () => window.removeEventListener("pointermove", move);
        },
      );
    },
    { scope: root },
  );

  return (
    <main ref={root} className={styles.hero}>
      <div aria-hidden="true">
        <div className={`${styles.cloud} ${styles.low}`} data-cloud="low">
          <Cloud file="cloud_c" width={1400} height={428} />
        </div>
        <div className={`${styles.cloud} ${styles.left}`} data-cloud="left">
          <Cloud file="cloud_b" width={1400} height={471} />
        </div>
        <div className={`${styles.cloud} ${styles.right}`} data-cloud="right">
          <Cloud file="cloud_a" width={1400} height={562} />
        </div>
      </div>

      <div className={styles.land} data-land>
        <div className={styles.fill} data-depth="14">
          <Image
            src="/landing/meadow.webp"
            width={2048}
            height={1152}
            alt="Clay AI agents on a flowery hill: one works on a laptop, one waves at you, two are talking and others walk by."
            preload
            unoptimized
            style={{ opacity: alive ? 0 : 1 }}
          />
          <Meadow onReady={ready} />
        </div>
      </div>

      <div className={styles.front} aria-hidden="true">
        {["left", "right"].map((side) => (
          <div key={side} data-front className={styles[`front_${side}`]}>
            <div data-depth="46">
              <Image
                src={`/landing/front_${side}.webp`}
                width={1600}
                height={900}
                alt=""
                unoptimized
              />
            </div>
          </div>
        ))}
      </div>

      <div className={styles.words} data-words>
        <Image
          className={styles.logo}
          data-rise
          src="/brand/aikya-logo-white.svg"
          width={134}
          height={34}
          alt="Aikya"
          loading="eager"
        />
        <h1>
          Run a company <br />
          of AI agents
        </h1>
        <p data-rise>
          Give each one a name, a voice and a job in your own 3D office. Aikya
          is open source and early, so come build it with us.
        </p>
        <div className={styles.actions} data-rise>
          <button type="button" onClick={() => setDemo(true)}>
            <Play size={16} fill="currentColor" aria-hidden="true" /> View demo
          </button>
          <a href={GITHUB} target="_blank" rel="noreferrer">
            <GitHubMark /> View on GitHub
          </a>
        </div>
      </div>

      <DemoDialog open={demo} onClose={() => setDemo(false)} />
    </main>
  );
}

function Cloud(props: { file: string; width: number; height: number }) {
  return (
    <Image
      src={`/landing/${props.file}.webp`}
      width={props.width}
      height={props.height}
      alt=""
      loading="eager"
      unoptimized
    />
  );
}

function GitHubMark() {
  return (
    <svg
      aria-hidden="true"
      width="19"
      height="19"
      viewBox="0 0 16 16"
      fill="currentColor"
    >
      <path d="M8 0a8 8 0 0 0-2.53 15.59c.4.07.55-.17.55-.38v-1.49c-2.23.49-2.7-1.07-2.7-1.07-.36-.92-.89-1.17-.89-1.17-.73-.5.05-.49.05-.49.8.06 1.23.83 1.23.83.72 1.23 1.88.88 2.34.67.07-.52.28-.88.51-1.08-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.22 2.2.82a7.7 7.7 0 0 1 4 0c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.28.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.74.54 1.49v2.31c0 .21.15.46.55.38A8 8 0 0 0 8 0Z" />
    </svg>
  );
}
