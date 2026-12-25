import Image from "next/image";
import { ROOMS, type RoomId } from "./view";

/** Little 3D pictures of the rooms, bottom right, one above the other. Click one to go there. */
export default function RoomCards({
  room,
  onRoom,
}: {
  room: RoomId;
  onRoom: (room: RoomId) => void;
}) {
  return (
    <nav
      aria-label="Rooms"
      className="absolute right-4 bottom-4 flex flex-col gap-2"
    >
      {(Object.keys(ROOMS) as RoomId[]).map((id) => (
        <button
          key={id}
          type="button"
          aria-pressed={room === id}
          onClick={() => onRoom(id)}
          className={`group w-32 cursor-pointer rounded-2xl border p-2 text-center text-xs font-medium whitespace-nowrap outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 ${
            room === id
              ? "border-neutral-900 bg-white/30 text-neutral-900"
              : "border-neutral-300 bg-white/30 text-neutral-700 hover:bg-white/60 hover:text-neutral-900"
          }`}
        >
          <Image
            src={`/models/${id}.webp`}
            alt=""
            width={360}
            height={240}
            unoptimized
            className="aspect-[3/2] w-full object-contain transition-transform duration-200 group-hover:scale-105 motion-reduce:transition-none"
          />
          <span className="mt-1 block">{ROOMS[id].name}</span>
        </button>
      ))}
    </nav>
  );
}
