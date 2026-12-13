// Runs the open-source `resume-parser` package (perminder-klair, ISC license,
// v1.1.0 from npm, unmodified) on one .docx, .txt or .html file and prints its
// fields in the shape evaluation/ats_check.py --command expects (T6).
//
// What this wrapper changes, and why:
// - Linked-profile downloads are off (dictionary.profiles = []): the package
//   fetches any GitHub or LinkedIn page a resume links to.
// - mime 1 names (lookup, extension) are mapped to mime 2's: the package was
//   written for mime 1 but npm installs mime 2 alongside textract.
// - The package's index.js calls a function its own module doesn't export,
//   so this calls the internal parseResumeFile directly (the same parsing).
// - Its skills section is split on commas into a list. It doesn't split the
//   Experience section into jobs, so that comes back as `experience_text`.
const fs = require("fs");
const os = require("os");
const path = require("path");

const mime = require("mime");
if (!mime.lookup) {
  mime.lookup = (file) => mime.getType(file);
  mime.extension = (type) => mime.getExtension(type);
}
require("resume-parser/src/dictionary.js").profiles = [];
const parseIt = require("resume-parser/src/utils/parseIt.js");

console.log = (...a) => console.error(...a); // keep stdout for the JSON
require("tracer").setLevel?.("error");

const file = path.resolve(process.argv[2]);
const out = fs.mkdtempSync(path.join(os.tmpdir(), "resume-parser-"));
new Promise((resolve, reject) => parseIt.parseResumeFile(file, out, (name, error) => (error ? reject(error) : resolve(name))))
  .then(() => {
    const json = fs.readdirSync(out).find((f) => f.endsWith(".json"));
    const r = json ? JSON.parse(fs.readFileSync(path.join(out, json), "utf8")) : {};
    process.stdout.write(JSON.stringify({
      name: r.name || "",
      email: r.email || "",
      phone: r.phone || "",
      skills: (r.skills || "").split(/[,;|·•\n]/).map((s) => s.trim()).filter(Boolean),
      experience_text: r.experience || "",
      raw: r,
    }) + "\n");
  })
  .catch((e) => { console.error(e); process.exitCode = 1; })
  .finally(() => fs.rmSync(out, { recursive: true, force: true }));
