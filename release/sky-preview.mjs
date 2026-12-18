// Offline visual demo of the shipping React scene. No desktop IPC or credentials.
import { build } from "esbuild";
import { readFileSync, writeFileSync } from "node:fs";
const png = (path) =>
  "data:image/png;base64," + readFileSync(path).toString("base64");
const bundle = await build({
  stdin: {
    contents: `import React from 'react';
import {createRoot} from "react-dom/client";
import Cosmos from "./Cosmos";
createRoot(document.getElementById("root")).render(<Cosmos/>);`,
    loader: "tsx",
    resolveDir: process.cwd(),
  },
  bundle: true,
  format: "esm",
  write: false,
  minify: true,
  define: { "process.env.NODE_ENV": '"production"' },
});
const js = bundle.outputFiles[0].text.replace(
  "./spiral.png",
  png("spiral.png"),
);
const css = readFileSync("style.css", "utf8")
  .replaceAll("./galaxy.png", png("galaxy.png"))
  .replaceAll("./spiral.png", png("spiral.png"));
writeFileSync(
  "MK-Route-Galaxy.html",
  `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MK Route · Galaxy preview</title><style>
${css}
body{margin:0;overflow:hidden;padding:0;background:black}
#root{position:fixed;inset:0}
#root .universe{width:max(128vw,150vh);top:50%;left:50%;transform:translate(-63.5%,-50%);mask-image:none}
#root .universe:after{background:none}
#root .motion{top:auto;bottom:24px;right:24px}
header{position:fixed;top:0;left:24px;border:none;pointer-events:none}
header small{font-size:11px}
</style><div id="root"></div><header><img alt="" src="${png("src-tauri/icons/icon.png")}"><b>MK <span>ROUTE</span></b><small>Galaxy preview</small></header>
<script type="module">${js.replaceAll("</script", "<\\/script")}</script></html>`,
);
