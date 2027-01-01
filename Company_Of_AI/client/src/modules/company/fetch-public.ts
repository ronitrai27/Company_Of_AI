// Server only. Opens an address a user typed. It must never reach our own machines: every address, also after a
// redirect, is looked up first, and only public ones are connected to (this attack is called SSRF).
import { type LookupAddress, lookup } from "node:dns";
import http from "node:http";
import https from "node:https";
import { BlockList, isIP, type LookupFunction } from "node:net";
import { brotliDecompressSync, gunzipSync, inflateSync } from "node:zlib";

const MAX_BYTES = 5_000_000;
const MAX_REDIRECTS = 5;
const TIMEOUT = 20_000;

const inside = new BlockList();
for (const [net, bits] of [
  ["0.0.0.0", 8],
  ["10.0.0.0", 8],
  ["100.64.0.0", 10],
  ["127.0.0.0", 8],
  ["169.254.0.0", 16],
  ["172.16.0.0", 12],
  ["192.0.0.0", 24],
  ["192.0.2.0", 24],
  ["192.88.99.0", 24],
  ["192.168.0.0", 16],
  ["198.18.0.0", 15],
  ["198.51.100.0", 24],
  ["203.0.113.0", 24],
  ["224.0.0.0", 4],
  ["240.0.0.0", 4],
] as const)
  inside.addSubnet(net, bits, "ipv4");
// Only 2000::/3 is public, without the parts that can hide an IPv4 address or are for examples
const outside6 = new BlockList();
outside6.addSubnet("2000::", 3, "ipv6");
for (const [net, bits] of [
  ["2001::", 23],
  ["2001:db8::", 32],
  ["2002::", 16],
] as const)
  inside.addSubnet(net, bits, "ipv6");

export function isPublic(address: string): boolean {
  if (isIP(address) === 4) return !inside.check(address, "ipv4");
  return (
    isIP(address) === 6 &&
    outside6.check(address, "ipv6") &&
    !inside.check(address, "ipv6")
  );
}

/** Used by the connection itself, so the address that was checked is the one that is used. */
const publicOnly: LookupFunction = (host, options, done) => {
  lookup(host, { ...options, all: true }, (error, found) => {
    const addresses = (found ?? []) as LookupAddress[];
    if (error) return done(error, "", 4);
    if (!addresses.length || !addresses.every((a) => isPublic(a.address)))
      return done(new Error(`${host} is not a public address`), "", 4);
    if (options.all) return done(null, addresses);
    done(null, addresses[0].address, addresses[0].family);
  });
};

/** The text at a public web address. Throws if it cannot be read. */
export async function fetchPublic(address: string): Promise<string> {
  const signal = AbortSignal.timeout(TIMEOUT); // for all redirects together
  let url = new URL(address);
  for (let i = 0; i <= MAX_REDIRECTS; i++) {
    const answer = await get(url, signal);
    if (typeof answer === "string") return answer;
    url = answer;
  }
  throw new Error("too many redirects");
}

/** The text, or the address it sends us on to. */
function get(url: URL, signal: AbortSignal): Promise<string | URL> {
  if (!/^https?:$/.test(url.protocol) || url.port)
    throw new Error("only normal web addresses");
  const host = url.hostname.replace(/^\[|\]$/g, "");
  if (isIP(host) && !isPublic(host)) throw new Error("not a public address");

  return new Promise((resolve, reject) => {
    const { get } = url.protocol === "https:" ? https : http;
    const request = get(
      url,
      {
        lookup: publicOnly,
        signal,
        headers: {
          "user-agent": "Mozilla/5.0 (compatible; AikyaBot/1.0)",
          accept: "text/html,application/json,text/plain,*/*;q=0.5",
          "accept-encoding": "gzip, br",
        },
      },
      (res) => {
        const status = res.statusCode ?? 0;
        const next =
          status >= 300 && status < 400 && res.headers.location
            ? URL.parse(res.headers.location, url.href)
            : null;
        const type = res.headers["content-type"] ?? "text/plain";
        const problem = next
          ? null
          : status !== 200
            ? `it answered ${status}`
            : !/text|json|xml/i.test(type) && `it is a ${type}`;
        if (next || problem) {
          res.destroy();
          return next ? resolve(next) : reject(new Error(String(problem)));
        }

        const chunks: Buffer[] = [];
        let size = 0;
        res.on("data", (chunk: Buffer) => {
          size += chunk.length;
          if (size > MAX_BYTES) res.destroy(new Error("the page is too big"));
          chunks.push(chunk);
        });
        res.on("error", reject);
        res.on("end", () => {
          try {
            const body = unpack(
              Buffer.concat(chunks),
              res.headers["content-encoding"],
            );
            resolve(new TextDecoder(charset(type, body)).decode(body));
          } catch (error) {
            reject(error);
          }
        });
      },
    );
    request.on("error", reject);
  });
}

function unpack(body: Buffer, encoding = ""): Buffer {
  const limit = { maxOutputLength: MAX_BYTES * 4 }; // a small file can unpack into a huge one
  if (encoding === "gzip") return gunzipSync(body, limit);
  if (encoding === "br") return brotliDecompressSync(body, limit);
  if (encoding === "deflate") return inflateSync(body, limit);
  return body;
}

function charset(type: string, body: Buffer): string {
  const start = body.subarray(0, 2000).toString("latin1");
  const name = (type.match(/charset=["']?([\w-]+)/i) ??
    start.match(/<meta[^>]+charset=["']?([\w-]+)/i))?.[1];
  try {
    return new TextDecoder(name).encoding;
  } catch {
    return "utf-8";
  }
}
