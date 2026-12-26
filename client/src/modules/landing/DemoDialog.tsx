"use client";

// "View demo": a short tour of the office, the same recording as .github/images/demo.gif.
import gsap from "gsap";
import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import styles from "./hero.module.css";

export function DemoDialog({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const box = useRef<HTMLDialogElement>(null);
  const film = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    if (!open || !box.current) return;
    box.current.showModal();
    film.current?.play().catch(() => {}); // the controls are there if the browser says no
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const tween = gsap.from(box.current, {
      y: 60,
      scale: 0.86,
      opacity: 0,
      duration: 0.6,
      ease: "back.out(1.5)",
      clearProps: "all",
    });
    return () => {
      tween.revert();
    };
  }, [open]);

  return (
    <dialog
      ref={box}
      className={styles.demo}
      aria-label="A tour of the Aikya office"
      onClose={() => {
        film.current?.pause();
        onClose();
      }}
      // a click beside the film lands on the dialog itself
      onClick={(e) => e.target === box.current && box.current.close()}
      onKeyDown={() => {}}
    >
      <video
        ref={film}
        src="/landing/demo.mp4"
        width={960}
        height={570}
        controls
        loop
        muted
        playsInline
        preload="none"
      />
      <button
        type="button"
        aria-label="Close"
        onClick={() => box.current?.close()}
      >
        <X size={20} aria-hidden="true" />
      </button>
    </dialog>
  );
}
