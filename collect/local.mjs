// The page and its receiver on this computer, for tests. Nothing leaves it: recordings stay in memory until it stops.
//     node collect/local.mjs [port]
import { readFileSync } from "node:fs";
import http from "node:http";
import { receive } from "./receive.mjs";

export function memory() {
  const files = new Map();
  return {
    files,
    list: async folder => [...files.keys()].filter(p => p.startsWith(`${folder}/`)),
    write: async added => { for (const [path, bytes] of added) files.set(path, bytes); },
    remove: async paths => { for (const p of paths) files.delete(p); },
  };
}

if (import.meta.main ?? process.argv[1] === import.meta.filename) {
  const store = memory(), port = +(process.argv[2] ?? 8000);
  http.createServer(async (q, a) => {
    if (q.method === "GET" && q.url === "/") return a.setHeader("Content-Type", "text/html").end(readFileSync(new URL("../fast_test/record_others.html", import.meta.url)));
    const parts = []; for await (const p of q) parts.push(p);
    if (q.method === "POST" && q.url === "/") {       // Netlify's forms service does this part online
      console.log("message", Buffer.concat(parts).length, "bytes");
      return a.end("ok");
    }
    const r = await receive(new Request(`http://localhost${q.url}`, { method: q.method, headers: { "content-length": q.headers["content-length"] ?? "0" },
      body: parts.length ? Buffer.concat(parts) : undefined }), store);
    console.log(q.method, q.url.split("?")[0].replace(/\w{8}$/, "CODE"), r.status);
    a.writeHead(r.status, { "Content-Type": r.headers.get("Content-Type") ?? "text/plain" }).end(Buffer.from(await r.arrayBuffer()));
  }).listen(port, () => console.log(`http://localhost:${port}/`));
}
