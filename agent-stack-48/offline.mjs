import {readFile, writeFile} from "node:fs/promises";
const read = name => readFile(new URL(name, import.meta.url), "utf8");
const [template, core, examples] = await Promise.all(["index.html", "audit.mjs", "examples.json"].map(read));
const page = template
  .replace('import {auditMigration, LIMIT} from "./audit.mjs";', () => core)
  .replace('const examples = await (await fetch("./examples.json")).json();',
    () => "const examples = " + examples.replaceAll("<", "\\u003c") + ";");
await writeFile(process.argv[2] ?? "API-Migrant.html", page);
