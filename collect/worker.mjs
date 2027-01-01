// The Cloudflare Worker behind the volunteers' page. Cloudflare shows site/ by itself, so only /upload, /counts, /message and
// /recordings/CODE come here. HF_TOKEN and SUPPORT_INBOX are secrets in Cloudflare, never in the code or the page.
import { commit, listFiles } from "@huggingface/hub";
import { DurableObject } from "cloudflare:workers";
import { receive } from "./receive.mjs";

// The private Hugging Face bucket.
const bucket = env => {
  const access = { repo: { type: "bucket", name: env.HF_BUCKET }, accessToken: env.HF_TOKEN, hubUrl: env.HF_URL };
  return {
    async list(path) {
      const files = [];
      try {
        for await (const f of listFiles({ ...access, path })) if (f.type === "file") files.push(f.path);
      } catch (e) { if (e.statusCode !== 404) throw e; }      // the folder comes with its first file
      return files;
    },
    write: files => commit({ ...access, title: "", operations: files.map(([path, bytes]) => ({ operation: "addOrUpdate", path, content: new Blob([bytes]) })) }),
    remove: paths => commit({ ...access, title: "", operations: paths.map(path => ({ operation: "delete", path })) }),
  };
};

// Checking and saving a recording takes more computing than the 10 ms a free Worker gets. A Durable Object gets 30 seconds, also for
// free, so the work happens here. Nothing is kept in it.
export class Receiver extends DurableObject {
  async fetch(request) {
    if (new URL(request.url).pathname !== "/counts") return receive(request, bucket(this.env), mail => this.env.EMAIL.send({ ...mail, to: this.env.SUPPORT_INBOX }));
    if (!(this.until > Date.now())) {                         // one listing every 5 minutes, however many visitors there are
      const answer = await receive(request, bucket(this.env));
      if (!answer.ok) return answer;
      [this.counts, this.until] = [await answer.text(), Date.now() + 300_000];
    }
    return new Response(this.counts, { headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
  }
}

export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url), { RECEIVER } = env;
    if (!/^\/(upload|counts|message|recordings\/\w+)$/.test(pathname)) return new Response("", { status: 404 });
    const who = request.headers.get("cf-connecting-ip") ?? "";      // phones often share one address, so the limits are not low
    const { success } = await (pathname === "/message" ? env.MESSAGES : env.REQUESTS).limit({ key: who });
    if (!success) return new Response("Too many requests. Try again in a minute.", { status: 429 });
    return RECEIVER.get(pathname === "/counts" ? RECEIVER.idFromName("counts") : RECEIVER.newUniqueId()).fetch(request);
  },
};
