import {handlers, answer} from "../lib/netlify.mjs";
import {Refused, MAX_BODY} from "../lib/handlers.mjs";

export default async req => {
  try {
    if (req.method !== "POST") throw new Refused(405, "Use POST.");
    if (Number(req.headers.get("content-length") || 0) > MAX_BODY) throw new Refused(413, "The upload is too big.");
    let form;
    try { form = await req.formData(); } catch { throw new Refused(422, "The upload is not from the page"); }
    const clips = [];
    for (const f of form.getAll("clip")) {
      if (typeof f === "string") throw new Refused(422, "The upload is not from the page");
      clips.push({name: f.name, bytes: new Uint8Array(await f.arrayBuffer())});
    }
    return Response.json(await handlers().upload({consent: String(form.get("consent") || ""), clips}), {status: 201});
  } catch (e) { return answer(e); }
};
export const config = {path: "/upload"};
