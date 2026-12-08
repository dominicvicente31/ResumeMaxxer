# OpenResume's parser for the T6 check

[OpenResume](https://github.com/xitanggg/open-resume) has an open-source resume parser (PDF only, single column, English), built to show how a tracking system reads a resume. `entry.ts` runs it on one file and prints the fields in the shape `evaluation/ats_check.py --command` expects. Its only change to the parser's output: the skills section's lines are split on commas into a list.

OpenResume is licensed under AGPL-3.0, so none of its code is in this repository: clone it next to these files and build locally. The clone, `node_modules/` and the built `openresume_parse.cjs` are git-ignored.

```
cd evaluation/openresume
git clone https://github.com/xitanggg/open-resume.git
git -C open-resume checkout 4f8255a2c763479837f69f1dccf2a3338730cd79   # the commit used on Dec 8, 2026
npm install --ignore-scripts
npm run build
cd ../..
python -m evaluation.ats_check --formats pdf --command "node evaluation/openresume/openresume_parse.cjs {file}"
```

`--ignore-scripts` skips building `canvas`, which pdf.js only needs for drawing pages; it prints "Cannot polyfill DOMMatrix" warnings, which are harmless for reading text. Results: `docs/T4_T7_EXPORT.md`.
