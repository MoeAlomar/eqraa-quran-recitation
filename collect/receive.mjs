// Answers the volunteers' page: /upload, /counts, /recordings/CODE and /message. The page sends one person's clips in a few small zips.
//
// The store holds two kinds of files:
//   recordings/CODE/1-of-3.zip          what the page sent
//   index/CODE.DEVICE.1-of-3.AYAH_AYAH  empty notes. Their names say who has sent and which ayat, so one listing tells us everything.
//   index/CODE.deleted                  someone deleted this recording. fetch.py then deletes the owner's copy too.
// There is no way to list or download recordings through here.
import { CODE, check } from "./check.mjs";

const BIGGEST = 4_300_000;       // bytes in one upload. The page sends at most about 4.2 million.
const BIGGEST_MESSAGE = 7_100_000; // with one picture of up to 7 million
const MOST_NOTES = 8_000;        // then uploads stop, so nobody can fill the storage. 8,000 uploads are at most 34 GB.
const NOTE = new TextEncoder().encode("\n");
const say = (status, body = "") => new Response(status === 204 ? null : body, { status, headers: { "Cache-Control": "no-store" } });

const read = notes => notes.map(path => {
  const [code, device, part, ayat = ""] = path.split("/").pop().split(".");
  return { path, code, device, deleted: device === "deleted", last: !!part && part.split("-of-")[0] === part.split("-of-")[1], ayat: ayat ? ayat.split("_") : [] };
});

async function upload(request, url, store) {
  const [, i, n] = `${url.searchParams.get("part") ?? "1-of-1"}`.match(/^([1-9]\d?)-of-([1-9]\d?)$/) ?? [];
  if (!i || +i > +n || +n > 12) return say(422, "This part doesn't exist");
  if (+request.headers.get("content-length") > BIGGEST) return say(413, "The file is too big");
  const bytes = new Uint8Array(await request.arrayBuffer());
  if (bytes.length > BIGGEST) return say(413, "The file is too big");
  let sent;
  try { sent = check(bytes); } catch (e) { if (e.refused) return say(422, e.message); throw e; }
  const notes = read(await store.list("index"));
  if (notes.length >= MOST_NOTES) return say(507, "There is no room left");
  if (notes.some(x => x.deleted && x.code === sent.code)) return say(410, "This recording was deleted");
  // One set from each device. The same recording may come again, when a phone didn't get our answer the first time.
  if (notes.some(x => x.device === sent.device && x.code !== sent.code && x.last)) return say(409, "We already have recordings from this device");
  const part = `${i}-of-${n}`;
  await store.write([[`recordings/${sent.code}/${part}.zip`, bytes], [`index/${sent.code}.${sent.device}.${part}.${sent.ayat.join("_")}`, NOTE]]);
  return say(201);
}

// How many training voices recorded each ayah. Only numbers, so the page can choose the ayat that have the fewest.
async function counts(store) {
  const seen = new Set(read(await store.list("index")).flatMap(x => x.ayat.map(id => `${x.code} ${id}`))), sum = {};
  for (const x of seen) { const id = x.split(" ")[1]; sum[id] = (sum[id] ?? 0) + 1; }
  return Response.json(sum, { headers: { "Cache-Control": "no-store" } });
}

async function remove(code, store) {
  const mine = read(await store.list("index")).filter(x => x.code === code && !x.deleted);
  if (!CODE.test(code) || !mine.length) return say(404, "We have no recording with this code");
  // First the note, then the recording: if this stops halfway, the deletion is still known. The device's notes go too, so it may send again.
  await store.write([[`index/${code}.deleted`, NOTE]]);
  await store.remove([...await store.list(`recordings/${code}`), ...mine.map(x => x.path)]);
  return say(204);
}

// The form under every screen: one message becomes one email to us.
const KINDS = { complaint: "شكوى", suggestion: "اقتراح", question: "استفسار" };
async function message(request, send) {
  if (+request.headers.get("content-length") > BIGGEST_MESSAGE) return say(413, "The message is too big");
  const form = await request.formData(), word = (name, most) => `${form.get(name) ?? ""}`.trim().slice(0, most);
  if (word("website", 1)) return say(201);                     // people can't see this field. Only spam programs fill it.
  const title = word("title", 120).replace(/\s+/g, " "), text = word("message", 3000), email = word("email", 200), ayah = word("ayah", 7), picture = form.get("picture");
  if (!Object.hasOwn(KINDS, word("kind", 20)) || !title || !text) return say(422, "Something is missing");
  if (email && !/^[^\s@<>",;]+@[^\s@<>",;]+\.[^\s@<>",;]+$/.test(email)) return say(422, "The email address is wrong");
  const type = picture?.type?.match(/^image\/(png|jpe?g|webp|heic|heif|gif)$/)?.[1];
  if (picture?.size && (!type || picture.size > 7_000_000)) return say(422, "The picture can't be used");
  await send({ from: { email: "support@eqraa.website", name: "إقرأ" }, subject: `${KINDS[word("kind", 20)]}: ${title}`,
    text: `${text}\n${ayah && `\nالآية: ${ayah}`}${email && `\nالبريد: ${email}`}`,
    ...(email && { replyTo: email }),
    ...(picture?.size && { attachments: [{ filename: `screenshot.${type}`, type: `image/${type}`, disposition: "attachment", content: await picture.arrayBuffer() }] }) });
  return say(201);
}

export async function receive(request, store, send) {
  const url = new URL(request.url), { method } = request, code = url.pathname.match(/^\/recordings\/(\w+)$/)?.[1];
  try {
    if (method === "POST" && url.pathname === "/upload") return await upload(request, url, store);
    if (method === "GET" && url.pathname === "/counts") return await counts(store);
    if (method === "POST" && url.pathname === "/message") return await message(request, send);
    if (method === "DELETE" && code) return await remove(code, store);
    return say(404);
  } catch (e) {
    console.error(`${method} failed: ${e.message}`);       // no names, codes or addresses
    return say(502, "The storage didn't answer");
  }
}
