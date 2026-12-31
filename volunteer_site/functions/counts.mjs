import {handlers, answer} from "../lib/netlify.mjs";

export default async () => {
  try {
    return Response.json(await handlers().counts(), {headers: {"Cache-Control": "no-store"}});
  } catch (e) { return answer(e); }
};
export const config = {path: "/counts"};
