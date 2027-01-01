// One app in the dialog: its logo, what it is for or whose account it is, and its button.
// Disconnecting asks once more, because agents lose the app at that moment.
import { Loader2 } from "lucide-react";
import Image from "next/image";
import { useState } from "react";
import { type App, type Connection, logoOf } from "./apps";

const button =
  "h-9 shrink-0 cursor-pointer rounded-xl px-3.5 text-[13px] font-medium outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2 disabled:cursor-default disabled:opacity-50";
const light = `${button} border border-neutral-300 text-neutral-900 enabled:hover:bg-neutral-100`;
const dark = `${button} bg-neutral-900 text-white enabled:hover:bg-neutral-700`;
const red = `${button} bg-red-600 text-white enabled:hover:bg-red-700`;

export function AppRow({
  app,
  connection,
  busy,
  connecting,
  disabled,
  onConnect,
  onDisconnect,
}: {
  app: App;
  connection?: Connection;
  /** this app is being connected or disconnected */
  busy: boolean;
  /** its login is on its way */
  connecting: boolean;
  /** some app is */
  disabled: boolean;
  onConnect: () => void;
  onDisconnect: () => void;
}) {
  const [sure, setSure] = useState(false);
  const on = connection?.state === "connected";
  const expired = connection?.state === "expired" && !connecting;
  const action = on ? "Disconnect" : expired ? "Reconnect" : "Connect";

  return (
    <li className="flex h-16 items-center gap-3">
      <span className="grid size-10 shrink-0 place-items-center rounded-xl border border-neutral-300 bg-white">
        <Image
          src={logoOf(app)}
          alt=""
          width={24}
          height={24}
          unoptimized
          className="size-6 object-contain"
        />
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{app.name}</p>
        <p
          title={connection?.account}
          className={`truncate text-xs ${on ? "text-emerald-700" : expired ? "text-amber-700" : "text-neutral-600"}`}
        >
          {on
            ? (connection.account ?? "Connected")
            : expired
              ? "Access expired"
              : connecting
                ? "Connecting"
                : app.about}
        </p>
      </div>

      {busy || (connecting && !on) ? (
        <span className="grid h-9 w-20 place-items-center">
          <Loader2
            className="size-4 animate-spin text-neutral-600"
            role="img"
            aria-label={`Working on ${app.name}`}
          />
        </span>
      ) : on && sure ? (
        <span className="flex gap-1.5">
          <button
            type="button"
            onClick={() => setSure(false)}
            className={light}
          >
            Keep
          </button>
          <button
            type="button"
            aria-label={`Yes, disconnect ${app.name}`}
            disabled={disabled}
            onClick={() => {
              setSure(false);
              onDisconnect();
            }}
            className={red}
          >
            Disconnect
          </button>
        </span>
      ) : (
        <button
          type="button"
          aria-label={`${action} ${app.name}`}
          disabled={disabled}
          onClick={() => (on ? setSure(true) : onConnect())}
          className={on ? light : dark}
        >
          {action}
        </button>
      )}
    </li>
  );
}
