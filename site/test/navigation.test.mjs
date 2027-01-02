import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const read = (path) => readFileSync(new URL("../" + path, import.meta.url), "utf8");
const json = (name) => JSON.parse(read("data/" + name));
const scope = vm.createContext({});
vm.runInContext(read("command_palette.js"), scope);
const { buildItems, scoreMatch } = scope.CommandPalette;
const index = json("search_index.json");
const items = buildItems(index);
const rank = (q) => items.map((item) => [item, scoreMatch(item, q)]).filter(([, s]) => s > 0).sort((a, b) => b[1] - a[1]).map(([i]) => i);
const home = read("index.html");
const tabs = [...home.matchAll(/data-tab="([a-z]+)"[^>]*>([^<]+)</g)].map(([, id, label]) => [id, label.replace("&amp;", "&")]);

test("quick jump finds every tab by its navigation label", () => {
  assert.equal(tabs.length, 12);
  for (const [id, label] of tabs) assert.equal(rank(label)[0]?.action.tab, id, label);
});

test("quick jump ranks exact codes and force names first", () => {
  for (const [code] of index.codes) assert.equal(rank(code)[0].tag, `Code ${code}`, code);
  for (const [slug, name] of index.forces) assert.equal(rank(name)[0].action.href, `/dossier/?force=${slug}`, name);
  assert.equal(rank("psni")[0].action.href, "/dossier/?force=northern-ireland");
  assert.equal(rank("gmp")[0].action.href, "/dossier/?force=greater-manchester");
  assert.equal(rank("zzzz-nothing").length, 0);
});

test("quick jump links point at real views", () => {
  const sources = json("nations.json").panels.map((p) => p.id);
  const views = { justice: ["harm", "courts", "poca", "fno"], evaluation: ["benchmark", "future", "pilot", "sources"] };
  for (const { action } of items) {
    const url = new URL(action.href, "https://example.test");
    if (url.pathname !== "/") continue;
    const tab = url.hash.slice(1);
    assert.ok(tabs.some(([id]) => id === tab), action.href);
    if (url.searchParams.has("source")) assert.ok(sources.includes(url.searchParams.get("source")));
    if (url.searchParams.has("view")) assert.ok(views[tab].includes(url.searchParams.get("view")), action.href);
  }
});

test("the map offers a long-run trend exactly where one exists", () => {
  const listed = JSON.parse(read("app.js").match(/NO_TREND = new Set\((\[[^\]]*\])\)/)[1]);
  const history = json("historical_summary.json").pfa_quarterly;
  const crime = json("all_crime_bundle.json");
  const missing = crime.taxonomy.map((t) => t.name).filter((n) => !Object.hasOwn(history.national_ew43, n));
  assert.deepEqual([...listed].sort(), missing.sort());
  for (const force of crime.forces) {
    for (const { name } of crime.taxonomy) {
      if (!listed.includes(name)) assert.ok(history.forces[force][name]?.filter(Number.isFinite).length >= 4, `${force} ${name}`);
    }
  }
});

test("dossier slugs match the identifiers used by the map and the appeals index", () => {
  const dossiers = json("dossiers_bundle.json").dossiers;
  const appeals = new Set(json("appeal-sources.json").forces.map((f) => f.slug));
  for (const [name, profile] of Object.entries(json("all_crime_bundle.json").force_profiles)) {
    assert.equal(dossiers[profile.police_uk_id]?.force_name, name);
  }
  for (const slug of Object.keys(dossiers)) assert.ok(appeals.has(slug), slug);
});
