import Avatar from "./Avatar";

export type ShellUser = {
  id: string;
  name: string;
  email: string;
  image?: string | null;
  guest: boolean;
};

/** Who is logged in. A guest's email is made up by the server, so they are not shown it. */
export default function UserCard({ user }: { user: ShellUser }) {
  const detail = user.guest ? "Not signed up yet" : user.email;

  return (
    <div
      title={`${user.name}, ${detail}`}
      className="flex items-center gap-3 rounded-xl border border-neutral-300 bg-white p-2 rail:-mx-0.5 rail:justify-center rail:p-0.5"
    >
      <Avatar id={user.id} image={user.image} />
      <div className="min-w-0 rail:sr-only">
        <p className="truncate text-sm font-medium text-neutral-900">
          {user.name}
        </p>
        <p className="truncate text-xs text-neutral-600">{detail}</p>
      </div>
    </div>
  );
}
