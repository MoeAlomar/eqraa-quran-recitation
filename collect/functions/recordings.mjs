// The Netlify function behind the volunteers' page. It alone knows the key to the private Hugging Face bucket:
// HF_TOKEN and HF_BUCKET ("name/bucket") are set in Netlify, never in the code or the page.
import { commit, listFiles } from "@huggingface/hub";
import { receive } from "../receive.mjs";

const access = () => ({ repo: { type: "bucket", name: Netlify.env.get("HF_BUCKET") }, accessToken: Netlify.env.get("HF_TOKEN") });

const bucket = {
  async list(path) {
    const files = [];
    try {
      for await (const f of listFiles({ ...access(), path })) if (f.type === "file") files.push(f.path);
    } catch (e) { if (e.statusCode !== 404) throw e; }      // the folder comes with its first file
    return files;
  },
  write: files => commit({ ...access(), title: "", operations: files.map(([path, bytes]) => ({ operation: "addOrUpdate", path, content: new Blob([bytes]) })) }),
  remove: paths => commit({ ...access(), title: "", operations: paths.map(path => ({ operation: "delete", path })) }),
};

export default request => receive(request, bucket);

export const config = {
  path: ["/upload", "/counts", "/recordings/:code"],
  rateLimit: { action: "rate_limit", aggregateBy: ["ip", "domain"], windowSize: 60, windowLimit: 60 },      // phones often share one address, so not too low
};
