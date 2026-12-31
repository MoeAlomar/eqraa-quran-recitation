// Makes site/, the folder that Netlify shows: the recording page and nothing else.
import { cpSync } from "node:fs";
cpSync("../fast_test/record_others.html", "site/index.html");
