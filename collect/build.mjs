// Makes site/, the folder that Cloudflare shows: the recording page and nothing else.
import { cpSync, mkdirSync, writeFileSync } from "node:fs";
mkdirSync("site", { recursive: true });
cpSync("../fast_test/record_others.html", "site/index.html");
writeFileSync("site/_headers", "/*\n  X-Frame-Options: DENY\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: no-referrer\n");
