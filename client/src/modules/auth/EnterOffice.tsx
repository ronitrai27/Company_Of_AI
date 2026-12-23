"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { toast } from "sonner";
import { AikyaMark } from "@/modules/brand/AikyaMark";
import { AUTH_TOAST, HOME } from "./flow";

/** Long enough to read the toast and see the logo bloom. */
const READ_TIME = 1500;

/** The logo for a moment, a success toast, and on to the office. */
export default function EnterOffice({ message }: { message: string }) {
  const router = useRouter();

  useEffect(() => {
    toast.success(message, { id: AUTH_TOAST });
    const timer = setTimeout(() => router.replace(HOME), READ_TIME);
    return () => clearTimeout(timer);
  }, [message, router]);

  return <AikyaMark className="size-16 overflow-visible" />;
}
