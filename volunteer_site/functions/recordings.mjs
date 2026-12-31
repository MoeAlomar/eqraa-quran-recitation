import {handlers, answer} from "../lib/netlify.mjs";
import {Refused} from "../lib/handlers.mjs";

export default async (req, context) => {
  try {
    if (req.method !== "DELETE") throw new Refused(405, "Use DELETE.");
    await handlers().remove(String(context.params.code || ""));
    return new Response(null, {status: 204});
  } catch (e) { return answer(e); }
};
export const config = {path: "/recordings/:code"};
