// Bundles entry.ts with OpenResume's parser into openresume_parse.cjs (git-ignored).
// OPEN_RESUME points at a clone of https://github.com/xitanggg/open-resume (see README.md).
import { build } from "esbuild";
import path from "path";
import { fileURLToPath } from "url";

const here = path.dirname(fileURLToPath(import.meta.url));
const clone = process.env.OPEN_RESUME || path.join(here, "open-resume");
const lib = path.join(clone, "src/app/lib");
const modules = path.join(here, "node_modules");

await build({
  entryPoints: [path.join(here, "entry.ts")], bundle: true, platform: "node", format: "cjs",
  outfile: path.join(here, "openresume_parse.cjs"), logLevel: "warning", nodePaths: [modules],
  plugins: [{ name: "alias", setup(b) {
    // OpenResume imports its own code as "lib/..."
    b.onResolve({ filter: /^lib\// }, (a) => b.resolve("./" + a.path.slice(4), { resolveDir: lib, kind: a.kind }));
    // Its browser build of pdf.js, swapped for the Node one
    b.onResolve({ filter: /^pdfjs-dist$/ }, () => ({ path: path.join(modules, "pdfjs-dist/legacy/build/pdf.js") }));
    b.onResolve({ filter: /^pdfjs-dist\/build\/pdf\.worker\.entry$/ }, () => ({ path: path.join(here, "shims/worker-entry.js") }));
  }}],
  external: ["canvas", "path2d-polyfill", "pdfjs-dist/legacy/build/pdf.worker.js"],
});
console.log("Built", path.join(here, "openresume_parse.cjs"));
