// Runs OpenResume's own parser (AGPL-3.0, unmodified, from its repo) on one PDF and
// prints the fields in the shape evaluation/ats_check.py --command expects.
// The only change to its output: the skills section's lines are split on commas
// and similar separators into a list, since OpenResume keeps them as lines.
import { parseResumeFromPdf } from "lib/parse-resume-from-pdf";
import { pathToFileURL } from "url";

console.log = (...a: any[]) => console.error(...a); // pdf.js warns on stdout; keep stdout for the JSON

(async () => {
  const r: any = await parseResumeFromPdf(pathToFileURL(process.argv[2]).href);
  const skills = [...r.skills.descriptions, ...r.skills.featuredSkills.map((s: any) => s.skill)]
    .flatMap((line: string) => line.split(/[,;|·•]/)).map((s: string) => s.trim()).filter(Boolean);
  const jobs = (r.workExperiences || []).filter((w: any) => w.company || w.jobTitle || w.date);
  const out = {
    name: r.profile.name, email: r.profile.email, phone: r.profile.phone, skills,
    experience: jobs.map((w: any) => ({ title: w.jobTitle, organization: w.company, dates: w.date })),
  };
  process.stdout.write(JSON.stringify(out) + "\n");
})().catch((e) => { console.error(e); process.exit(1); });
