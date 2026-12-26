#!/usr/bin/env node
// lint-skills.mjs: structural linter, no dependencies.
//
// Errors:   S1 SKILL.md exists · S2 frontmatter name and description · S3 name matches folder
//           S4 description <= 1024 chars, single-quoted · S5 SKILL.md <= 500 lines, required sections
//           S8 relative links resolve · S9 kebab-case file names · P1 private data
//           P2 vendor-specific tool names inside skills/ · V1 versions and manifests agree
// Warnings: S6 reference > 300 lines · S7 reference without a link back to SKILL.md

import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { basename, dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const findings = [];
const report = (level) => (file, rule, message) =>
  findings.push({ level, text: `${level} ${rule}  ${relative(ROOT, file).replaceAll("\\", "/")}: ${message}` });
const err = report("ERROR");
const warn = report("WARN ");
const read = (file) => readFileSync(file, "utf8").replaceAll("\r\n", "\n");

const SKIP = new Set([".git", "node_modules", "results", "__pycache__"]);
function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    if (SKIP.has(name)) return [];
    const path = join(dir, name);
    return statSync(path).isDirectory() ? walk(path) : [path];
  });
}

const files = walk(ROOT);
const skillsDir = join(ROOT, "skills");
const skills = readdirSync(skillsDir).map((d) => join(skillsDir, d)).filter((p) => statSync(p).isDirectory());

for (const dir of skills) {
  const file = join(dir, "SKILL.md");
  if (!existsSync(file)) {
    err(dir, "S1", "missing SKILL.md");
    continue;
  }
  const text = read(file);
  const front = text.match(/^---\n([\s\S]*?)\n---\n/)?.[1];
  const name = front?.match(/^name:\s*(\S+)\s*$/m)?.[1];
  const description = front?.match(/^description:\s*'(.*)'\s*$/m)?.[1];
  if (!name) err(file, "S2", "frontmatter needs `name`");
  if (!description) err(file, "S2", "frontmatter needs `description` in single quotes");
  if (name && name !== basename(dir)) err(file, "S3", `name "${name}" does not match the folder`);
  if (description?.length > 1024) err(file, "S4", `description has ${description.length} characters`);
  if (text.split("\n").length > 500) err(file, "S5", "more than 500 lines");
  for (const section of ["When to Use", "Core Process", "References"]) {
    if (!text.includes(`\n## ${section}\n`)) err(file, "S5", `missing section "${section}"`);
  }
  const refs = join(dir, "references");
  for (const ref of existsSync(refs) ? readdirSync(refs).filter((f) => f.endsWith(".md")) : []) {
    const path = join(refs, ref);
    if (!/^[a-z0-9]+(-[a-z0-9]+)*\.md$/.test(ref)) err(path, "S9", "use kebab-case");
    if (read(path).split("\n").length > 300) warn(path, "S6", "more than 300 lines");
    if (!read(path).split("\n").slice(0, 5).join("\n").includes("SKILL.md")) warn(path, "S7", "no link back to SKILL.md");
    if (!text.includes(`references/${ref}`)) err(path, "S8", "not linked from SKILL.md");
  }
}

for (const file of files.filter((f) => f.endsWith(".md"))) {
  const prose = read(file).replace(/```[\s\S]*?```/g, "");
  for (const [, link] of prose.matchAll(/\]\(([^)\s]+)\)/g)) {
    if (/^(https?:|mailto:|#)/.test(link)) continue;
    if (!existsSync(resolve(dirname(file), link.split("#")[0]))) err(file, "S8", `broken link "${link}"`);
  }
}

const PRIVATE = [
  [/\/Users\/[a-z]/i, "path in a personal folder"],
  [/C:\\Users\\[a-z]/i, "path in a personal folder"],
  [/[\w.+-]+@(gmail|hotmail|outlook|icloud|yahoo)\.\w+/i, "personal email"],
];
const VENDOR = [/\bmcp__\w+/, /\bCLAUDE_[A-Z_]+/, /\.(claude|cursor|codex|gemini)\//];
for (const file of files) {
  if (file.endsWith("lint-skills.mjs")) continue;
  const text = read(file);
  for (const [pattern, message] of PRIVATE) if (pattern.test(text)) err(file, "P1", message);
  if (file.startsWith(skillsDir)) {
    for (const pattern of VENDOR) if (pattern.test(text)) err(file, "P2", `vendor-specific: ${text.match(pattern)[0]}`);
  }
}

const manifestFile = join(ROOT, ".claude-plugin", "plugin.json");
const plugin = JSON.parse(read(manifestFile));
const market = JSON.parse(read(join(ROOT, ".claude-plugin", "marketplace.json")));
const latest = read(join(ROOT, "CHANGELOG.md")).match(/^## \[(\d+\.\d+\.\d+)\]/m)?.[1];
if (plugin.version !== latest) err(manifestFile, "V1", `version ${plugin.version}, but CHANGELOG.md says ${latest}`);
if (!market.plugins.some((p) => p.name === plugin.name)) err(manifestFile, "V1", "plugin not listed in marketplace.json");

const errors = findings.filter((f) => f.level === "ERROR").length;
for (const f of findings) console.log(f.text);
console.log(`${errors} errors, ${findings.length - errors} warnings, ${skills.length} skill(s), ${files.length} files`);
process.exit(errors ? 1 : 0);
