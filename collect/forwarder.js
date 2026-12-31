// A Cloudflare Worker that gives the recording page its own address. It passes each visit on to the server and brings the answer back.
// It keeps nothing. SERVER is a variable in the Worker's settings, such as 8090-abc.instabox.tech: change it there when the server moves.
const RESTING = `<!DOCTYPE html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>إقرأ</title><body style="font:20px/1.8 system-ui;text-align:center;padding:20vh 20px">الصفحة متوقفة الآن. جرّب مرة أخرى بعد قليل.`;

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const wanted = url.hostname.replace(/^www\./, "");
    if (url.protocol === "http:" || url.hostname !== wanted) {   // one https address: phones need https for the microphone
      url.protocol = "https:";
      url.hostname = wanted;
      return Response.redirect(url, 301);
    }
    url.hostname = env.SERVER;
    let answer;
    try { answer = await fetch(new Request(url, request), { redirect: "manual" }); } catch { answer = null; }
    const page = request.method === "GET" && url.pathname === "/";
    if (page && (!answer || answer.status >= 500))
      return new Response(RESTING, { status: 503, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" } });
    return answer || new Response("offline", { status: 503 });
  },
};
