// The time zones and times of day to choose from.

/** One or two big cities per region, from west to east. */
const ZONES: [id: string, name: string][] = [
  ["Pacific/Honolulu", "Honolulu"],
  ["America/Los_Angeles", "Los Angeles"],
  ["America/Denver", "Denver"],
  ["America/Chicago", "Chicago"],
  ["America/New_York", "New York"],
  ["America/Sao_Paulo", "São Paulo"],
  ["UTC", "UTC"],
  ["Europe/London", "London"],
  ["Europe/Paris", "Paris, Berlin"],
  ["Africa/Lagos", "Lagos"],
  ["Africa/Johannesburg", "Johannesburg"],
  ["Africa/Nairobi", "Nairobi"],
  ["Asia/Dubai", "Dubai"],
  ["Asia/Karachi", "Karachi"],
  ["Asia/Kolkata", "India"],
  ["Asia/Dhaka", "Dhaka"],
  ["Asia/Bangkok", "Bangkok"],
  ["Asia/Singapore", "Singapore"],
  ["Asia/Tokyo", "Tokyo"],
  ["Australia/Sydney", "Sydney"],
  ["Pacific/Auckland", "Auckland"],
];

/** Browsers still report these under their old names, which Postgres and Linux no longer know. */
const RENAMED: Record<string, string> = {
  "Africa/Asmera": "Africa/Asmara",
  "America/Buenos_Aires": "America/Argentina/Buenos_Aires",
  "America/Catamarca": "America/Argentina/Catamarca",
  "America/Cordoba": "America/Argentina/Cordoba",
  "America/Godthab": "America/Nuuk",
  "America/Indianapolis": "America/Indiana/Indianapolis",
  "America/Jujuy": "America/Argentina/Jujuy",
  "America/Louisville": "America/Kentucky/Louisville",
  "America/Mendoza": "America/Argentina/Mendoza",
  "Asia/Calcutta": "Asia/Kolkata",
  "Asia/Katmandu": "Asia/Kathmandu",
  "Asia/Rangoon": "Asia/Yangon",
  "Asia/Saigon": "Asia/Ho_Chi_Minh",
  "Atlantic/Faeroe": "Atlantic/Faroe",
  "Europe/Kiev": "Europe/Kyiv",
  "Pacific/Enderbury": "Pacific/Kanton",
  "Pacific/Ponape": "Pacific/Pohnpei",
  "Pacific/Truk": "Pacific/Chuuk",
};

export const currentZone = (id: string) => RENAMED[id] ?? id;

/** "GMT+5:30", as it is today. */
const offset = (timeZone: string) =>
  new Intl.DateTimeFormat("en", { timeZone, timeZoneName: "shortOffset" })
    .formatToParts()
    .find((part) => part.type === "timeZoneName")?.value;

/** The list, plus the chosen zone when it is not one of ours. */
export function zoneOptions(chosen: string) {
  const zones = ZONES.some(([id]) => id === chosen)
    ? ZONES
    : [
        [
          chosen,
          chosen.split("/").pop()?.replaceAll("_", " ") ?? chosen,
        ] as const,
        ...ZONES,
      ];
  return zones.map(([id, name]) => ({
    id,
    name,
    note: id === "UTC" ? undefined : offset(id),
  }));
}

const HALF_HOURS = Array.from(
  { length: 48 },
  (_, i) =>
    `${String(Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`,
);

export const timeOptions = (chosen: string) =>
  [...new Set([...HALF_HOURS, chosen])].sort().map((id) => ({ id, name: id }));
