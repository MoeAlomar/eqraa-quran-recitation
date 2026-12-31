// The real store (Netlify Blobs) and the real dataset (Hugging Face), for the functions.
// The token is read from Netlify's environment variable HF_TOKEN and never reaches the page.
import {getStore} from "@netlify/blobs";
import {uploadFiles, listFiles, deleteFiles} from "@huggingface/hub";
import {makeHandlers, Refused} from "./handlers.mjs";
import plan from "./plan.mjs";

const DATASET = process.env.HF_DATASET || "MoeAlomar/eqraa-recordings";
const repo = {type: "dataset", name: DATASET};

function store() {
  const s = getStore({name: "eqraa", consistency: "strong"});
  return {get: k => s.get(k, {type: "json"}), set: (k, v) => s.setJSON(k, v), delete: k => s.delete(k)};
}

function token() {
  if (!process.env.HF_TOKEN) throw new Refused(503, "The site is not set up yet.");
  return process.env.HF_TOKEN;
}

function hub() {
  return {
    upload: (files, title) => uploadFiles({repo, accessToken: token(), commitTitle: title,
      files: files.map(f => ({path: f.path, content: new Blob([f.bytes])}))}),
    async remove(code, title) {
      const accessToken = token();
      const paths = [];
      for await (const f of listFiles({repo, accessToken, path: `recordings/${code}`, recursive: true}))
        if (f.type === "file") paths.push(f.path);
      if (paths.length) await deleteFiles({repo, accessToken, paths, commitTitle: title});
      // A deleted file stays in the dataset's history, so squash the history into one commit.
      const r = await fetch(`https://huggingface.co/api/datasets/${DATASET}/super-squash/main`, {
        method: "POST", headers: {Authorization: `Bearer ${accessToken}`, "Content-Type": "application/json"},
        body: JSON.stringify({message: "Recordings, after a deletion"})});
      if (!r.ok) console.error("super-squash failed", r.status);   // the files are gone from the dataset either way
    },
  };
}

export const handlers = () => makeHandlers({store: store(), hub: hub(), plan, perHour: Number(process.env.UPLOADS_PER_HOUR || 300)});

export function answer(e) {
  if (e instanceof Refused) return Response.json({detail: e.message}, {status: e.status});
  console.error(e);
  return Response.json({detail: "Something went wrong. Please try again."}, {status: 502});
}
