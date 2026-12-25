import { ArrowLeft } from "lucide-react";

import { AGENTS } from "@/modules/office/agents";
import styles from "../hero.module.css";

const steps = [
  ["rox", "I’ll coordinate the launch. Karan, who should we invite first?"],
  [
    "karan",
    "Small design studios lose track of feedback across email threads. Let’s start with five studios.",
  ],
  [
    "riya",
    "I’ve narrowed the first release to shared comments and one-click approvals.",
  ],
  [
    "sara",
    "The invite is ready for review. “Turn scattered client feedback into one clear approval. Try our private beta.”",
  ],
];

export default function Demo() {
  return (
    <main className={`${styles.hero} ${styles.demo}`}>
      <a href="/">
        <ArrowLeft size={16} /> Back to Aikya
      </a>
      <section>
        <p>Aikya · Example workflow</p>
        <h1>Plan a private beta for our design review app.</h1>
        {steps.map(([id, message]) => (
          <article key={id}>
            <div>
              <strong>{AGENTS.find((agent) => agent.id === id)?.name}</strong>
              <p>{message}</p>
            </div>
          </article>
        ))}
      </section>
    </main>
  );
}
