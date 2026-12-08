import { cp, mkdir, rm } from "node:fs/promises";

await rm("dist", { recursive: true, force: true });
await mkdir("dist/static", { recursive: true });
await cp("web/static/index.html", "dist/index.html");
await cp("web/static/app.js", "dist/static/app.js");
await cp("web/static/style.css", "dist/static/style.css");
