import {
  ChevronRight,
  CodeXml,
  House,
  Maximize,
  PanelLeft,
  Play,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import Image from "next/image";
import Crew from "./Crew";
import styles from "./hero.module.css";

export default function Hero() {
  return (
    <main className={styles.hero}>
      <header>
        <Image
          src="/brand/aikya-logo-dark.svg"
          width={118}
          height={30}
          alt="Aikya"
          loading="eager"
        />
        <span>
          <CodeXml size={17} aria-hidden="true" /> Open source
        </span>
      </header>
      <div className={styles.intro}>
        <h1>
          Your company,
          <br />
          run by <em>AI agents.</em>
        </h1>
        <p>
          Give Aikya a goal. Your agents research the market, plan the product,
          and coordinate the launch.
        </p>
        <div className={styles.actions}>
          <a href="https://github.com/ronitrai27/Company_Of_AI">
            <svg
              aria-hidden="true"
              width="20"
              height="20"
              viewBox="0 0 16 16"
              fill="currentColor"
            >
              <path d="M8 0a8 8 0 0 0-2.53 15.59c.4.07.55-.17.55-.38v-1.49c-2.23.49-2.7-1.07-2.7-1.07-.36-.92-.89-1.17-.89-1.17-.73-.5.05-.49.05-.49.8.06 1.23.83 1.23.83.72 1.23 1.88.88 2.34.67.07-.52.28-.88.51-1.08-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.22 2.2.82a7.7 7.7 0 0 1 4 0c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.28.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.74.54 1.49v2.31c0 .21.15.46.55.38A8 8 0 0 0 8 0Z" />
            </svg>
            View on GitHub
          </a>
          <a href="/demo">
            <Play size={16} fill="currentColor" aria-hidden="true" /> View demo
          </a>
        </div>
      </div>
      <div className={styles.stage}>
        <div
          className={styles.dashboard}
          role="img"
          aria-label="Aikya Home preview"
        >
          <aside>
            <Image
              src="/brand/aikya-logo-dark.svg"
              width={86}
              height={22}
              alt="Aikya"
            />
            <span>
              <House /> Home
            </span>
          </aside>
          <section>
            <div>
              <PanelLeft /> Aikya <ChevronRight /> Home
            </div>
            <Image
              src="/models/office.webp"
              width={360}
              height={240}
              loading="eager"
              unoptimized
              alt="Isometric Aikya office with desks and a meeting room"
            />
            <div>
              <Maximize />
              <ZoomOut />
              <ZoomIn />
            </div>
          </section>
        </div>
        <Crew />
      </div>
    </main>
  );
}
