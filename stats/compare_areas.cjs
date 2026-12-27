#!/usr/bin/env node
"use strict";

const fs = require("node:fs");
const { parseArgs } = require("node:util");
const { analyse } = require("../site/event_study.js");
const {
  fitSyntheticControl,
  inSpacePlaceboTest,
  inTimePlaceboTest,
  leaveOneDonorOut,
} = require("../site/synthetic_control.js");

const usage = "node stats/compare_areas.cjs --month YYYY-MM --checked-areas [--synthetic-control] study.csv reference.csv [more.csv ...] [--json]";
const header = "month,inner_reports,outer_reports,event_month";
const monthPattern = /^[1-9]\d{3}-(0[1-9]|1[0-2])$/;
const count = /^(0|[1-9]\d{0,8})$/;

function parseArea(csv, month) {
  const lines = csv.replace(/^\uFEFF/, "").replace(/\r?\n$/, "").split(/\r?\n/);
  if (lines.shift() !== header || !lines.length) throw Error("Expected a monthly Observatory CSV with data.");
  const rows = new Map();
  let marked = false, blank = false;
  for (const line of lines) {
    const fields = line.split(",");
    const [m, inner, outer, event] = fields;
    if (fields.length !== 4 || !monthPattern.test(m) || rows.has(m) ||
        [inner, outer].some(x => x !== "" && !count.test(x)) || !["", "0", "1"].includes(event)) {
      throw Error("Invalid row or duplicate month. Use unedited Observatory CSVs.");
    }
    if (event === "") blank = true;
    else {
      marked = true;
      if ((event === "1") !== (month === m)) throw Error("Event marker disagrees with --month.");
    }
    rows.set(m, inner === "" || outer === "" ? null : Number(inner) + Number(outer));
  }
  if (marked && (blank || !rows.has(month))) throw Error("Incomplete event markers.");
  return rows;
}

function compare(csvs, month, checked, options = {}) {
  if (checked !== true) throw Error("Confirm same category, matching and non-overlap with --checked-areas.");
  if (!monthPattern.test(month) || csvs.length < 2) throw Error(usage);
  const areas = csvs.map(csv => parseArea(csv, month));
  const signatures = areas.map(rows => JSON.stringify([...rows].sort()));
  if (new Set(signatures).size !== areas.length) throw Error("Duplicate files or identical monthly area totals.");
  const calendar = [...new Set(areas.flatMap(rows => [...rows.keys()]))].sort();
  if (!areas.every(area => area.has(month))) throw Error("Event month must be in each export. Its counts may be blank.");
  const missing = areas.map(rows => calendar.filter(m => m !== month && rows.get(m) == null));
  const complete = calendar.filter(m => m !== month && areas.every(rows => rows.get(m) != null));
  // Use the same months for every reference, including the pooled series.
  // Otherwise a change in available areas could masquerade as a trend.
  const references = areas.slice(1);
  function against(name, controls) {
    const series = complete.map(m => ({
      month: m, focus: areas[0].get(m),
      comparison: controls.reduce((sum, row) => sum + row.get(m), 0),
    }));
    const result = analyse({ series, eventMonth: month });
    const prior = result.pretrend.interval;
    if (prior && (prior[0] > 1 || prior[1] < 1)) {
      result.warnings.push("The earlier comparison also suggests a difference between areas.");
    }
    return { name, ...result };
  }
  const results = references.map((rows, i) => against("Reference " + (i + 1), [rows]));
  const ratios = results.map(r => r.seasonal.sparse ? null : r.seasonal.ratio);
  const range = references.length > 1 && !ratios.includes(null) ? [Math.min(...ratios), Math.max(...ratios)] : null;
  if (references.length > 1) results.push(against("Pooled references", references));
  const report = {
    month, complete, missing, results, range,
    notice: "Descriptive only. Displacement, changes in reporting, population or policing and shared trends can affect these counts. No causal or individual attribution.",
  };

  if (options && options.syntheticControl === true) {
    const preIndices = [];
    const postIndices = [];
    complete.forEach((m, idx) => {
      if (m < month) preIndices.push(idx);
      else if (m > month) postIndices.push(idx);
    });
    if (references.length < 3) {
      report.syntheticControl = {
        available: false,
        donorCount: references.length,
        preCount: preIndices.length,
        postCount: postIndices.length,
        reason: `Synthetic control requires at least 3 donor reference CSVs (received ${references.length}).`,
      };
    } else if (preIndices.length < 3 || postIndices.length < 1) {
      report.syntheticControl = {
        available: false,
        donorCount: references.length,
        preCount: preIndices.length,
        postCount: postIndices.length,
        reason: `Synthetic control requires at least 3 common pre-event months and 1 post-event month (found ${preIndices.length} pre, ${postIndices.length} post).`,
      };
    } else {
      const treatedSeries = complete.map(m => areas[0].get(m));
      const donorPool = references.map((rows, i) => ({
        id: "Reference " + (i + 1),
        name: "Reference " + (i + 1),
        values: complete.map(m => rows.get(m)),
      }));
      const ridge = options.ridge ?? 1e-6;
      const fit = fitSyntheticControl({
        treated: treatedSeries,
        donors: donorPool,
        preIndices,
        postIndices,
        ridge,
      });
      const inSpacePlacebo = inSpacePlaceboTest({
        treated: treatedSeries,
        donors: donorPool,
        preIndices,
        postIndices,
        ridge,
      });
      const inTimePlacebo = preIndices.length >= 6
        ? inTimePlaceboTest({
            treated: treatedSeries,
            donors: donorPool,
            preIndices,
            backdateSteps: Math.min(6, Math.floor(preIndices.length / 2)),
            ridge,
          })
        : null;
      const lodo = leaveOneDonorOut({
        treated: treatedSeries,
        donors: donorPool,
        preIndices,
        postIndices,
        ridge,
      });
      report.syntheticControl = {
        available: true,
        months: complete,
        preMonths: preIndices.map(i => complete[i]),
        postMonths: postIndices.map(i => complete[i]),
        donorCount: donorPool.length,
        fit,
        inSpacePlacebo,
        inTimePlacebo,
        leaveOneDonorOut: lodo,
        notice: "Convex-hull synthetic control (Abadie–Diamond–Hainmueller) over common non-event months. Descriptive counterfactual only; inspect pre-RMSPE, placebos and leave-one-donor-out envelope.",
      };
    }
  }
  return report;
}

function render(report) {
  const number = v => v == null ? "unavailable" : v.toFixed(3);
  const span = v => v ? v.map(number).join(" to ") : "unavailable";
  const lines = [
    report.notice, "Event " + report.month + " omitted. Each area includes both inner and outer reports.",
    "Common months outside the event: " + (report.complete.join(", ") || "none"),
    ...report.missing.map((months, i) => (i ? "Reference " + i : "Study") + " gaps relative to other exports: " + (months.join(", ") || "none")),
    "Relative change of study versus reference. 1 means equal proportional change.",
    "Seasonal compares up to six months year on year. Pretrend repeats this for five earlier months.",
    "Immediate compares matched offsets either side of the event, without seasonal adjustment.",
    "Approximate 95% intervals assume independent counts and one common change ratio across pairs.",
  ];
  for (const result of report.results) {
    lines.push("", result.name);
    for (const key of ["seasonal", "pretrend", "immediate"]) {
      const v = result[key];
      lines.push(`  ${key}  ${v.informative}/${v.n}/${v.n + v.omitted.length} informative/complete/planned pairs`,
        `    daily ratios  study ${number(v.focus.rateRatio)}  reference ${number(v.comparison.rateRatio)}`,
        `    matched ratio ${number(v.ratio)}  ${v.sparse ? "sparse, interval withheld" : "95% interval " + span(v.interval)}`);
    }
    lines.push("  Seasonal omit-one-pair range " + span(result.seasonal.leaveOneOut), ...result.warnings);
  }
  if (report.results.length > 1) {
    lines.push("", "Seasonal ratio range across individual references " + span(report.range));
    if (!report.range) lines.push("At least one reference has insufficient support for this range.");
    else if (report.range[0] < 1 && report.range[1] > 1) lines.push("Direction changes with reference choice.");
  }
  if (report.syntheticControl) {
    const sc = report.syntheticControl;
    lines.push("", "Synthetic Control (Abadie–Diamond–Hainmueller convex-hull)");
    if (!sc.available) {
      lines.push("  Unavailable: " + sc.reason);
    } else {
      const topW = sc.fit.topWeights.map(w => `${w.name}=${w.weight.toFixed(3)}`).join(", ");
      const pct = sc.fit.averagePostPctChange == null ? "unavailable" : sc.fit.averagePostPctChange.toFixed(1) + "%";
      const ratioStr = Number.isFinite(sc.fit.rmspeRatio) ? sc.fit.rmspeRatio.toFixed(3) : "Infinity";
      lines.push(
        "  " + sc.notice,
        `  Donors: ${sc.donorCount} · Pre months: ${sc.preMonths.length} · Post months: ${sc.postMonths.length}`,
        `  Top weights: ${topW || "none"}`,
        `  Pre-RMSPE ${number(sc.fit.preRmspe)} · Post-RMSPE ${number(sc.fit.postRmspe)} · RMSPE ratio ${ratioStr}`,
        `  Average post gap ${number(sc.fit.averagePostEffect)} (${pct}) · Cumulative post gap ${number(sc.fit.cumulativePostEffect)}`,
        `  In-space placebo rank p-value: ${number(sc.inSpacePlacebo.pValue)} (rank ${sc.inSpacePlacebo.rank}/${sc.inSpacePlacebo.retainedPlacebosCount + 1}; ${sc.inSpacePlacebo.excludedPlacebosCount} poor-prefit donors excluded)`,
        `  Leave-one-donor-out average post gap envelope: ${span(sc.leaveOneDonorOut.averagePostEffectEnvelope)}${sc.leaveOneDonorOut.signFlipDetected ? " (SIGN FLIP DETECTED)" : ""}`,
      );
      if (sc.inTimePlacebo) {
        const itRatio = Number.isFinite(sc.inTimePlacebo.rmspeRatio) ? sc.inTimePlacebo.rmspeRatio.toFixed(3) : "Infinity";
        lines.push(`  In-time placebo (${sc.inTimePlacebo.backdateSteps}m backdate): RMSPE ratio ${itRatio}${sc.inTimePlacebo.spuriousJumpFlag ? " (SPURIOUS PRE-JUMP WARNING)" : ""}`);
      }
      if (sc.fit.poor_pre_fit && sc.fit.pre_fit_warning) {
        lines.push("  WARNING: " + sc.fit.pre_fit_warning);
      }
    }
  }
  return lines.join("\n");
}

if (require.main === module) {
  try {
    const { values, positionals } = parseArgs({ allowPositionals: true, options: {
      month: { type: "string" },
      "checked-areas": { type: "boolean" },
      "synthetic-control": { type: "boolean" },
      json: { type: "boolean" },
      help: { type: "boolean" },
    } });
    if (values.help) console.log(usage + "\n--checked-areas confirms matching, same category and mutual non-overlap.\n--synthetic-control appends convex-hull synthetic control, in-space placebo and LODO sensitivity (requires >=3 donor CSVs).");
    else {
      if (!values["checked-areas"]) throw Error("Confirm matching, same category and mutual non-overlap with --checked-areas.\n" + usage);
      if (!values.month || positionals.length < 2) throw Error(usage);
      const report = compare(
        positionals.map(path => fs.readFileSync(path, "utf8")),
        values.month,
        values["checked-areas"],
        { syntheticControl: Boolean(values["synthetic-control"]) }
      );
      console.log(values.json ? JSON.stringify(report, null, 2) : render(report));
    }
  } catch (error) {
    console.error(error.message);
    process.exitCode = 2;
  }
}
module.exports = { compare, render };
