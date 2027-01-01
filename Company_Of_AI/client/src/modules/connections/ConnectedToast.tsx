// Small toasts with the app's logo: "Gmail connected", and "Gmail access expired" with a button to log in again.
import Image from "next/image";
import { Toaster, toast } from "sonner";
import { type App, logoOf } from "./apps";

const IN_DIALOG = "connections";

export function showConnected(app: App, dialogOpen: boolean) {
  toast(`${app.name} connected`, {
    id: `connected-${app.slug}`,
    toasterId: dialogOpen ? IN_DIALOG : undefined,
    icon: <Image src={logoOf(app)} alt="" width={20} height={20} unoptimized />,
    // as wide as its text, in the middle
    style: {
      fontFamily: "inherit",
      width: "fit-content",
      insetInline: 0,
      marginInline: "auto",
      padding: "10px 16px 10px 14px",
      borderRadius: 14,
    },
  });
}

/** Stays until it is answered: agents can't use the app until then. */
export function showExpired(app: App, reconnect: () => void) {
  toast(`${app.name} access expired`, {
    id: `expired-${app.slug}`,
    description: "Your agents can't use it until you reconnect.",
    duration: Number.POSITIVE_INFINITY,
    closeButton: true,
    icon: <Image src={logoOf(app)} alt="" width={20} height={20} unoptimized />,
    action: { label: "Reconnect", onClick: reconnect },
    style: { fontFamily: "inherit", borderRadius: 14 },
  });
}

export const hideExpired = (app: App) => toast.dismiss(`expired-${app.slug}`);

/** An open dialog covers the page's own toasts, so it needs a place for them inside. */
export const DialogToaster = () => (
  <Toaster id={IN_DIALOG} position="top-center" />
);
