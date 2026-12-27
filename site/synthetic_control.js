/* UK Crime & Justice Open Observatory — Synthetic Control & Staggered Event Study Engine
 * Pure zero-dependency universal JS (Browser window.SyntheticControl + Node CJS/ESM)
 * Implements:
 *   1. Abadie–Diamond–Hainmueller (2010) Convex-Hull Synthetic Control (simplex solver)
 *   2. In-Space Placebo Permutation Test (with Abadie pre-RMSPE filter & fan-chart envelope)
 *   3. In-Time Placebo Backdating Test
 *   4. Leave-One-Donor-Out (LODO) Sensitivity Envelope
 *   5. Callaway & Sant'Anna (2021) Staggered Difference-in-Differences Event Study
 * Version: 0.3.0 · Strictly neutral aggregate counterfactual inference · Zero PII
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (root && typeof root === "object") {
    root.SyntheticControl = api;
  }
  if (typeof module === "object" && module && module.exports) {
    Object.assign(module.exports, api);
  }
})(
  typeof globalThis !== "undefined"
    ? globalThis
    : typeof window !== "undefined"
      ? window
      : this,
  function () {
    "use strict";

    const VERSION = "0.3.0";
    const Z_95 = 1.959963984540054;

    // =========================================================================
    // 1. Numeric, Statistical & Deterministic PRNG Helpers
    // =========================================================================

    function roundTo(val, digits = 6) {
      if (val === null || val === undefined || !Number.isFinite(val)) return null;
      const f = Math.pow(10, digits);
      return Math.round(val * f) / f;
    }

    function erfc(x) {
      const ax = Math.abs(x);
      if (ax === 0) return 1.0;
      if (ax > 26) return x > 0 ? 0.0 : 2.0;
      const t = 1.0 / (1.0 + 0.5 * ax);
      const ans =
        t *
        Math.exp(
          -ax * ax -
            1.26551223 +
            t *
              (1.00002368 +
                t *
                  (0.37409196 +
                    t *
                      (0.09678418 +
                        t *
                          (-0.18628806 +
                            t *
                              (0.27886807 +
                                t *
                                  (-1.13520398 +
                                    t *
                                      (1.48851587 +
                                        t * (-0.82215223 + t * 0.17087277))))))))
        );
      return x >= 0 ? ans : 2.0 - ans;
    }

    function normalTwoSidedP(z) {
      if (!Number.isFinite(z)) return null;
      return Math.min(1, Math.max(0, erfc(Math.abs(z) / Math.SQRT2)));
    }

    function quantile(sortedVals, q) {
      if (!sortedVals || sortedVals.length === 0) return null;
      if (sortedVals.length === 1) return sortedVals[0];
      const pos = (sortedVals.length - 1) * q;
      const base = Math.floor(pos);
      const rest = pos - base;
      if (sortedVals[base + 1] !== undefined) {
        return sortedVals[base] + rest * (sortedVals[base + 1] - sortedVals[base]);
      }
      return sortedVals[base];
    }

    /**
     * Deterministic mulberry32 PRNG for reproducible wild bootstrap & randomization inference.
     */
    function createRng(seed = 20261227) {
      let a = (Number(seed) >>> 0) || 1;
      return function next() {
        a = (a + 0x6d2b79f5) >>> 0;
        let t = Math.imul(a ^ (a >>> 15), 1 | a);
        t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
      };
    }

    function normalDraw(rng) {
      const u1 = Math.max(1e-12, rng());
      const u2 = rng();
      return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
    }

    /**
     * Exact Euclidean projection onto the probability simplex {w >= 0, sum(w) = 1}
     * via Duchi, Shalev-Shwartz, Singer & Chandra (2008), O(J log J).
     */
    function projectToSimplex(v) {
      const n = v.length;
      if (n === 0) return [];
      if (n === 1) return [1];
      const u = Array.from(v).sort((a, b) => b - a);
      let cssv = 0;
      let rho = -1;
      for (let i = 0; i < n; i++) {
        cssv += u[i];
        const t = (cssv - 1) / (i + 1);
        if (u[i] - t > 0) rho = i;
      }
      let sumTop = 0;
      for (let i = 0; i <= rho; i++) sumTop += u[i];
      const theta = (sumTop - 1) / (rho + 1);
      const w = new Array(n);
      let total = 0;
      for (let i = 0; i < n; i++) {
        const val = v[i] - theta;
        w[i] = val > 0 ? val : 0;
        total += w[i];
      }
      if (total > 0) {
        for (let i = 0; i < n; i++) w[i] /= total;
      } else {
        for (let i = 0; i < n; i++) w[i] = 1 / n;
      }
      return w;
    }

    /**
     * Normalize donor input formats into [{ id, name, values: number[] }].
     * Accepts:
     *   - Array<{ id, name?, values: number[] }>
     *   - Array<number[]>
     *   - Record<string, number[]>
     */
    function normalizeDonors(donors) {
      if (!donors) return [];
      if (Array.isArray(donors)) {
        return donors.map((d, idx) => {
          if (Array.isArray(d)) {
            return { id: `donor_${idx + 1}`, name: `Donor ${idx + 1}`, values: d.map(Number) };
          }
          if (d && Array.isArray(d.values)) {
            const id = String(d.id ?? d.name ?? `donor_${idx + 1}`);
            return { id, name: String(d.name ?? id), values: d.values.map(Number) };
          }
          throw new TypeError(`Invalid donor entry at index ${idx}.`);
        });
      }
      if (typeof donors === "object") {
        return Object.entries(donors).map(([id, values]) => {
          if (!Array.isArray(values)) {
            throw new TypeError(`Donor "${id}" must map to a numeric array.`);
          }
          return { id: String(id), name: String(id), values: values.map(Number) };
        });
      }
      throw new TypeError("donors must be an array of {id, values}, a 2D array, or a Record<id, number[]>.");
    }

    /**
     * Solve convex quadratic program on the probability simplex:
     *   min_{w in Delta}  0.5 * w^T H w - b^T w
     * Uses FISTA with adaptive gradient restart (O'Donoghue & Candes 2015) plus
     * exact Pairwise Frank-Wolfe polishing to achieve machine-tight KKT optimality.
     */
    function solveSimplexQP(H, b, options = {}) {
      const J = b.length;
      if (J === 0) return { weights: [], iterations: 0, kktGap: 0, converged: true };
      if (J === 1) return { weights: [1], iterations: 0, kktGap: 0, converged: true };

      const maxIter = Math.max(200, Math.round(options.maxIter || 2500));
      const tol = Number(options.tol ?? 1e-10);

      // Compute Lipschitz constant L = ||H||_2 via power iteration (fallback to Frobenius norm)
      let v = new Array(J).fill(1 / Math.sqrt(J));
      let L = 0;
      for (let it = 0; it < 20; it++) {
        const Hv = new Array(J).fill(0);
        let norm = 0;
        for (let i = 0; i < J; i++) {
          let s = 0;
          const row = H[i];
          for (let j = 0; j < J; j++) s += row[j] * v[j];
          Hv[i] = s;
          norm += s * s;
        }
        norm = Math.sqrt(norm);
        if (norm <= 1e-15) {
          L = 1;
          break;
        }
        L = norm;
        for (let i = 0; i < J; i++) v[i] = Hv[i] / norm;
      }
      const step = 1 / Math.max(L, 1e-12);

      // Initialize at best single donor (exact vertex minimizer)
      let bestVertex = 0;
      let bestVertexObj = Infinity;
      for (let j = 0; j < J; j++) {
        const obj = 0.5 * H[j][j] - b[j];
        if (obj < bestVertexObj) {
          bestVertexObj = obj;
          bestVertex = j;
        }
      }
      let w = new Array(J).fill(0);
      w[bestVertex] = 1;
      let y = w.slice();
      let t = 1;

      const gradAt = (vec) => {
        const g = new Array(J);
        for (let i = 0; i < J; i++) {
          let s = -b[i];
          const row = H[i];
          for (let j = 0; j < J; j++) s += row[j] * vec[j];
          g[i] = s;
        }
        return g;
      };

      const computeKktGap = (vec, g) => {
        let dot = 0;
        let minG = Infinity;
        for (let i = 0; i < J; i++) {
          dot += g[i] * vec[i];
          if (g[i] < minG) minG = g[i];
        }
        return Math.max(0, dot - minG);
      };

      let iter = 0;
      let kktGap = Infinity;

      for (iter = 1; iter <= maxIter; iter++) {
        const g = gradAt(y);
        const candidate = new Array(J);
        for (let i = 0; i < J; i++) candidate[i] = y[i] - step * g[i];
        const wNext = projectToSimplex(candidate);

        // Adaptive restart when momentum opposes negative gradient
        let restartDot = 0;
        for (let i = 0; i < J; i++) restartDot += (y[i] - wNext[i]) * (wNext[i] - w[i]);

        if (restartDot > 0) {
          t = 1;
          y = wNext.slice();
        } else {
          const tNext = 0.5 * (1 + Math.sqrt(1 + 4 * t * t));
          const beta = (t - 1) / tNext;
          for (let i = 0; i < J; i++) y[i] = wNext[i] + beta * (wNext[i] - w[i]);
          t = tNext;
        }
        w = wNext;

        if (iter % 25 === 0 || iter === maxIter) {
          const gw = gradAt(w);
          kktGap = computeKktGap(w, gw);
          if (kktGap <= tol) break;
        }
      }

      // Pairwise Frank-Wolfe exact line-search polishing for tight boundary sparsity
      if (kktGap > tol) {
        for (let pf = 0; pf < 300; pf++) {
          const g = gradAt(w);
          let fwIdx = 0;
          let minG = g[0];
          let awayIdx = -1;
          let maxActiveG = -Infinity;
          let dot = 0;
          for (let i = 0; i < J; i++) {
            dot += g[i] * w[i];
            if (g[i] < minG) {
              minG = g[i];
              fwIdx = i;
            }
            if (w[i] > 1e-14 && g[i] > maxActiveG) {
              maxActiveG = g[i];
              awayIdx = i;
            }
          }
          kktGap = Math.max(0, dot - minG);
          if (kktGap <= tol || awayIdx < 0 || awayIdx === fwIdx) break;

          // Exact 1D step along d = e_{fwIdx} - e_{awayIdx}, alpha in [0, w[awayIdx]]
          const numer = g[awayIdx] - g[fwIdx];
          const denom = H[fwIdx][fwIdx] + H[awayIdx][awayIdx] - 2 * H[fwIdx][awayIdx];
          if (numer <= 0 || denom <= 1e-18) break;
          const alpha = Math.min(w[awayIdx], numer / denom);
          w[fwIdx] += alpha;
          w[awayIdx] -= alpha;
          if (w[awayIdx] < 1e-15) w[awayIdx] = 0;
          iter += 1;
        }
      }

      // Final renormalization to guarantee sum(w) === 1 and w_j >= 0 cleanly
      let wSum = 0;
      for (let i = 0; i < J; i++) {
        if (w[i] < 1e-12) w[i] = 0;
        wSum += w[i];
      }
      if (wSum > 0) {
        for (let i = 0; i < J; i++) w[i] /= wSum;
      }

      const finalGap = computeKktGap(w, gradAt(w));
      return {
        weights: w,
        iterations: iter,
        kktGap: finalGap,
        converged: finalGap <= Math.max(tol * 100, 1e-7),
      };
    }

    // =========================================================================
    // 2. Abadie–Diamond–Hainmueller Convex-Hull Synthetic Control
    // =========================================================================

    function fitSyntheticControl({
      treated,
      donors,
      preIndices,
      postIndices,
      ridge = 1e-6,
      demean = false,
      poorPreFitRelThreshold = 0.15,
      poorPreFitSdThreshold = 0.65,
      maxIter = 2500,
      tol = 1e-10,
    } = {}) {
      if (!Array.isArray(treated) || treated.length === 0) {
        throw new TypeError("treated must be a non-empty numeric array.");
      }
      const normDonors = normalizeDonors(donors);
      if (normDonors.length === 0) {
        throw new RangeError("At least 1 donor series is required.");
      }

      const T = treated.length;
      const treatedNums = treated.map(Number);
      for (const d of normDonors) {
        if (d.values.length !== T) {
          throw new RangeError(
            `Donor "${d.id}" length (${d.values.length}) does not match treated length (${T}).`
          );
        }
      }

      const preIdx = Array.isArray(preIndices) ? preIndices.filter((i) => Number.isInteger(i) && i >= 0 && i < T) : [];
      const postIdx = Array.isArray(postIndices) ? postIndices.filter((i) => Number.isInteger(i) && i >= 0 && i < T) : [];
      if (preIdx.length < 2) {
        throw new RangeError("At least 2 pre-intervention indices are required.");
      }
      if (postIdx.length < 1) {
        throw new RangeError("At least 1 post-intervention index is required.");
      }

      // Filter pre/post indices where treated and all donors are finite
      const validPre = preIdx.filter(
        (t) => Number.isFinite(treatedNums[t]) && normDonors.every((d) => Number.isFinite(d.values[t]))
      );
      const validPost = postIdx.filter(
        (t) => Number.isFinite(treatedNums[t]) && normDonors.every((d) => Number.isFinite(d.values[t]))
      );
      if (validPre.length < 2) {
        throw new RangeError("Fewer than 2 complete pre-intervention periods without missing values.");
      }
      if (validPost.length < 1) {
        throw new RangeError("Fewer than 1 complete post-intervention period without missing values.");
      }

      const J = normDonors.length;
      const T0 = validPre.length;

      // Compute pre-period means & shared scale for numerically well-conditioned ridge
      let treatedPreMean = 0;
      for (const t of validPre) treatedPreMean += treatedNums[t];
      treatedPreMean /= T0;

      let treatedPreVar = 0;
      let treatedPreSqSum = 0;
      for (const t of validPre) {
        const diff = treatedNums[t] - treatedPreMean;
        treatedPreVar += diff * diff;
        treatedPreSqSum += treatedNums[t] * treatedNums[t];
      }
      const treatedPreSd = Math.sqrt(treatedPreVar / Math.max(1, T0 - 1));

      const donorPreMeans = normDonors.map((d) => {
        let s = 0;
        for (const t of validPre) s += d.values[t];
        return s / T0;
      });
      const minDonorPreMean = Math.min(...donorPreMeans);
      const maxDonorPreMean = Math.max(...donorPreMeans);
      const outsideConvexHull =
        !demean && (treatedPreMean < minDonorPreMean - 1e-9 || treatedPreMean > maxDonorPreMean + 1e-9);

      // Shared scale factor (preserves exact level convex-hull weights while keeping ridge scale-invariant)
      const rmsScale = Math.sqrt(treatedPreSqSum / T0);
      const scale = Math.max(1e-6, demean ? treatedPreSd || 1 : rmsScale || treatedPreSd || 1);

      const yPre = new Array(T0);
      const XPre = Array.from({ length: J }, () => new Array(T0));
      for (let k = 0; k < T0; k++) {
        const t = validPre[k];
        yPre[k] = (treatedNums[t] - (demean ? treatedPreMean : 0)) / scale;
        for (let j = 0; j < J; j++) {
          XPre[j][k] = (normDonors[j].values[t] - (demean ? donorPreMeans[j] : 0)) / scale;
        }
      }

      // Build QP: min 0.5 w^T H w - b^T w where obj = (1/T0)||y - Xw||^2 + ridge * ||w||^2
      // Gradient = (2/T0)(X^T X w - X^T y) + 2*ridge*w -> H = (2/T0) X^T X + 2*ridge*I, b = (2/T0) X^T y
      const lam = Math.max(0, Number(ridge ?? 1e-6));
      const H = Array.from({ length: J }, () => new Array(J).fill(0));
      const b = new Array(J).fill(0);
      const invT0 = 2 / T0;

      for (let i = 0; i < J; i++) {
        let bi = 0;
        const xi = XPre[i];
        for (let k = 0; k < T0; k++) bi += xi[k] * yPre[k];
        b[i] = invT0 * bi;

        for (let j = i; j < J; j++) {
          let hij = 0;
          const xj = XPre[j];
          for (let k = 0; k < T0; k++) hij += xi[k] * xj[k];
          const val = invT0 * hij + (i === j ? 2 * lam : 0);
          H[i][j] = val;
          H[j][i] = val;
        }
      }

      const solved = solveSimplexQP(H, b, { maxIter, tol });
      const w = solved.weights;

      // Optional intercept shift if demean=true (Doudchenko-Imbens), else 0 (standard Abadie SCM)
      let intercept = 0;
      if (demean) {
        let weightedDonorMean = 0;
        for (let j = 0; j < J; j++) weightedDonorMean += w[j] * donorPreMeans[j];
        intercept = treatedPreMean - weightedDonorMean;
      }

      // Construct full synthetic trajectory and gaps across 0..T-1
      const synthetic = new Array(T);
      const gaps = new Array(T);
      for (let t = 0; t < T; t++) {
        let valid = true;
        let synth = intercept;
        for (let j = 0; j < J; j++) {
          if (w[j] > 0) {
            const dj = normDonors[j].values[t];
            if (!Number.isFinite(dj)) {
              valid = false;
              break;
            }
            synth += w[j] * dj;
          }
        }
        synthetic[t] = valid ? synth : null;
        gaps[t] = valid && Number.isFinite(treatedNums[t]) ? treatedNums[t] - synth : null;
      }

      let preSqErr = 0;
      for (const t of validPre) preSqErr += gaps[t] * gaps[t];
      const preRmspe = Math.sqrt(preSqErr / T0);

      let postSqErr = 0;
      let cumulativePostEffect = 0;
      let postSynthSum = 0;
      let postTreatedSum = 0;
      for (const t of validPost) {
        postSqErr += gaps[t] * gaps[t];
        cumulativePostEffect += gaps[t];
        postSynthSum += synthetic[t];
        postTreatedSum += treatedNums[t];
      }
      const T1 = validPost.length;
      const postRmspe = Math.sqrt(postSqErr / T1);
      const rmspeRatio =
        preRmspe > 1e-12
          ? postRmspe / preRmspe
          : postRmspe > 1e-12
            ? Infinity
            : 1.0;

      const averagePostEffect = cumulativePostEffect / T1;
      const averagePostPctChange =
        Math.abs(postSynthSum) > 1e-12 ? (100 * cumulativePostEffect) / postSynthSum : null;

      // Effective donor count (inverse Herfindahl) and structured weights
      let sumW2 = 0;
      const weights = normDonors.map((d, j) => {
        sumW2 += w[j] * w[j];
        return {
          id: d.id,
          name: d.name,
          weight: w[j],
        };
      });
      const weightsById = {};
      for (const item of weights) weightsById[item.id] = item.weight;
      const sortedWeights = [...weights].sort((a, b) => b.weight - a.weight);
      const topWeights = sortedWeights
        .filter((x) => x.weight >= 0.001)
        .map((x) => ({ id: x.id, name: x.name, weight: roundTo(x.weight, 6) }));

      // Pre-fit quality diagnostics
      const preRmspeRel = Math.abs(treatedPreMean) > 1e-9 ? preRmspe / Math.abs(treatedPreMean) : preRmspe;
      const preRmspeToSd = treatedPreSd > 1e-9 ? preRmspe / treatedPreSd : null;
      const poorPreFit =
        preRmspeRel > poorPreFitRelThreshold ||
        (preRmspeToSd !== null && preRmspeToSd > poorPreFitSdThreshold && preRmspeRel > 0.05) ||
        (outsideConvexHull && preRmspeRel > 0.05);

      let preFitWarning = null;
      if (poorPreFit) {
        preFitWarning = outsideConvexHull
          ? `Poor pre-intervention fit: treated pre-mean (${treatedPreMean.toFixed(1)}) lies outside the donor convex hull [${minDonorPreMean.toFixed(1)}, ${maxDonorPreMean.toFixed(1)}]; pre-RMSPE is ${(preRmspeRel * 100).toFixed(1)}% of pre-mean.`
          : `Poor pre-intervention fit: pre-RMSPE (${preRmspe.toFixed(2)}) is ${(preRmspeRel * 100).toFixed(1)}% of pre-mean; interpret post-period gaps with extreme caution.`;
      }

      return {
        weights: sortedWeights,
        weightsById,
        topWeights,
        effectiveDonorCount: sumW2 > 0 ? roundTo(1 / sumW2, 3) : 0,
        donorCount: J,
        preCount: T0,
        postCount: T1,
        intercept: roundTo(intercept, 6),
        synthetic,
        gaps,
        preRmspe,
        postRmspe,
        rmspeRatio,
        treatedPreMean,
        treatedPreSd,
        preRmspeNormalized: preRmspeRel,
        preRmspeToSd,
        cumulativePostEffect,
        averagePostEffect,
        averagePostPctChange,
        postTreatedSum,
        postSyntheticSum: postSynthSum,
        outsideConvexHull,
        poor_pre_fit: poorPreFit,
        pre_fit_warning: preFitWarning,
        ridge: lam,
        demean: Boolean(demean),
        kktGap: solved.kktGap,
        iterations: solved.iterations,
        converged: solved.converged,
      };
    }

    // =========================================================================
    // 3. In-Space Placebo Permutation Test (Abadie et al. 2010)
    // =========================================================================

    function inSpacePlaceboTest({
      treated,
      donors,
      preIndices,
      postIndices,
      ridge = 1e-6,
      demean = false,
      maxPreRmspeMultiple = 5,
      includeTreatedInPlaceboDonors = false,
      treatedId = "treated",
    } = {}) {
      const normDonors = normalizeDonors(donors);
      if (normDonors.length < 2) {
        throw new RangeError("In-space placebo test requires at least 2 donors.");
      }

      const treatedFit = fitSyntheticControl({
        treated,
        donors: normDonors,
        preIndices,
        postIndices,
        ridge,
        demean,
      });

      const T = treated.length;
      const preThreshold =
        treatedFit.preRmspe > 1e-9
          ? maxPreRmspeMultiple * treatedFit.preRmspe
          : Infinity;

      const placebos = [];
      for (let j = 0; j < normDonors.length; j++) {
        const target = normDonors[j];
        const pool = normDonors.filter((_, idx) => idx !== j);
        if (includeTreatedInPlaceboDonors) {
          pool.push({ id: treatedId, name: treatedId, values: treated.map(Number) });
        }
        const fit = fitSyntheticControl({
          treated: target.values,
          donors: pool,
          preIndices,
          postIndices,
          ridge,
          demean,
        });
        const excluded = Number.isFinite(preThreshold) && fit.preRmspe > preThreshold;
        placebos.push({
          id: target.id,
          name: target.name,
          preRmspe: fit.preRmspe,
          postRmspe: fit.postRmspe,
          rmspeRatio: fit.rmspeRatio,
          averagePostEffect: fit.averagePostEffect,
          averagePostPctChange: fit.averagePostPctChange,
          cumulativePostEffect: fit.cumulativePostEffect,
          poor_pre_fit: fit.poor_pre_fit,
          excluded,
          gaps: fit.gaps,
        });
      }

      const retained = placebos.filter((p) => !p.excluded);
      const M = retained.length;

      // Exact Abadie rank permutation p-value on post/pre RMSPE ratio: rank / (M + 1)
      let geRatioCount = 0;
      let geAbsEffectCount = 0;
      let geSignedEffectCount = 0;
      let leSignedEffectCount = 0;
      const absTreatedEffect = Math.abs(treatedFit.averagePostEffect);

      for (const p of retained) {
        const pRatio = p.rmspeRatio;
        const tRatio = treatedFit.rmspeRatio;
        if (
          pRatio === tRatio ||
          (Number.isFinite(pRatio) && Number.isFinite(tRatio) && pRatio >= tRatio - 1e-12) ||
          (!Number.isFinite(pRatio) && Number.isFinite(tRatio))
        ) {
          geRatioCount += 1;
        }
        if (Math.abs(p.averagePostEffect) >= absTreatedEffect - 1e-12) {
          geAbsEffectCount += 1;
        }
        if (p.averagePostEffect >= treatedFit.averagePostEffect - 1e-12) {
          geSignedEffectCount += 1;
        }
        if (p.averagePostEffect <= treatedFit.averagePostEffect + 1e-12) {
          leSignedEffectCount += 1;
        }
      }

      const rank = 1 + geRatioCount;
      const pValue = (rank) / (M + 1);
      const twoSidedEffectPValue = (1 + geAbsEffectCount) / (M + 1);
      const oneSidedIncreasePValue = (1 + geSignedEffectCount) / (M + 1);
      const oneSidedDecreasePValue = (1 + leSignedEffectCount) / (M + 1);

      // Point-by-point placebo gap percentiles for fan-chart plotting
      const fanChartEnvelope = [];
      for (let t = 0; t < T; t++) {
        const vals = retained
          .map((p) => p.gaps[t])
          .filter((v) => v !== null && Number.isFinite(v))
          .sort((a, b) => a - b);
        fanChartEnvelope.push({
          index: t,
          treatedGap: treatedFit.gaps[t],
          min: vals.length ? vals[0] : null,
          p05: quantile(vals, 0.05),
          p10: quantile(vals, 0.1),
          median: quantile(vals, 0.5),
          p90: quantile(vals, 0.9),
          p95: quantile(vals, 0.95),
          max: vals.length ? vals[vals.length - 1] : null,
        });
      }

      return {
        treatedFit,
        rank,
        pValue,
        twoSidedEffectPValue,
        oneSidedIncreasePValue,
        oneSidedDecreasePValue,
        retainedPlacebosCount: M,
        excludedPlacebosCount: placebos.length - M,
        totalPlacebosCount: placebos.length,
        minPossiblePValue: 1 / (M + 1),
        maxPreRmspeMultiple,
        preRmspeCutoff: Number.isFinite(preThreshold) ? preThreshold : null,
        placebos,
        fanChartEnvelope,
      };
    }

    // =========================================================================
    // 4. In-Time Placebo Backdating Test
    // =========================================================================

    function inTimePlaceboTest({
      treated,
      donors,
      preIndices,
      backdateSteps = null,
      ridge = 1e-6,
      demean = false,
      spuriousRatioThreshold = 2.0,
    } = {}) {
      if (!Array.isArray(preIndices) || preIndices.length < 4) {
        throw new RangeError("In-time placebo test requires at least 4 pre-intervention indices.");
      }
      const sortedPre = [...preIndices].sort((a, b) => a - b);
      const defaultSteps = Math.max(2, Math.floor(sortedPre.length / 3));
      const steps =
        backdateSteps !== null && backdateSteps !== undefined
          ? Math.round(Number(backdateSteps))
          : defaultSteps;

      if (steps < 1 || sortedPre.length - steps < 2) {
        throw new RangeError(
          `Invalid backdateSteps=${steps} for ${sortedPre.length} pre-intervention periods (need >=2 placebo pre and >=1 placebo post).`
        );
      }

      const placeboPreIndices = sortedPre.slice(0, sortedPre.length - steps);
      const placeboPostIndices = sortedPre.slice(sortedPre.length - steps);

      const placeboFit = fitSyntheticControl({
        treated,
        donors,
        preIndices: placeboPreIndices,
        postIndices: placeboPostIndices,
        ridge,
        demean,
      });

      const spuriousJumpFlag =
        Number.isFinite(placeboFit.rmspeRatio) && placeboFit.rmspeRatio >= spuriousRatioThreshold;

      return {
        placeboFit,
        backdateSteps: steps,
        placeboPreIndices,
        placeboPostIndices,
        preRmspe: placeboFit.preRmspe,
        postRmspe: placeboFit.postRmspe,
        rmspeRatio: placeboFit.rmspeRatio,
        averagePostEffect: placeboFit.averagePostEffect,
        averagePostPctChange: placeboFit.averagePostPctChange,
        cumulativePostEffect: placeboFit.cumulativePostEffect,
        spuriousJumpFlag,
        spuriousRatioThreshold,
      };
    }

    // =========================================================================
    // 5. Leave-One-Donor-Out (LODO) Sensitivity Envelope
    // =========================================================================

    function leaveOneDonorOut({
      treated,
      donors,
      preIndices,
      postIndices,
      ridge = 1e-6,
      demean = false,
      minWeight = 0.005,
    } = {}) {
      const normDonors = normalizeDonors(donors);
      if (normDonors.length < 2) {
        throw new RangeError("Leave-one-donor-out requires at least 2 donors.");
      }

      const baseFit = fitSyntheticControl({
        treated,
        donors: normDonors,
        preIndices,
        postIndices,
        ridge,
        demean,
      });

      let positiveDonors = baseFit.weights.filter((x) => x.weight >= minWeight);
      if (positiveDonors.length === 0) {
        positiveDonors = baseFit.weights.slice(0, Math.min(3, baseFit.weights.length));
      }

      const droppedDonors = [];
      for (const pos of positiveDonors) {
        const remaining = normDonors.filter((d) => d.id !== pos.id);
        if (remaining.length === 0) continue;
        const refit = fitSyntheticControl({
          treated,
          donors: remaining,
          preIndices,
          postIndices,
          ridge,
          demean,
        });
        droppedDonors.push({
          droppedId: pos.id,
          droppedName: pos.name,
          originalWeight: pos.weight,
          preRmspe: refit.preRmspe,
          postRmspe: refit.postRmspe,
          rmspeRatio: refit.rmspeRatio,
          averagePostEffect: refit.averagePostEffect,
          averagePostPctChange: refit.averagePostPctChange,
          cumulativePostEffect: refit.cumulativePostEffect,
          poor_pre_fit: refit.poor_pre_fit,
          synthetic: refit.synthetic,
          gaps: refit.gaps,
        });
      }

      const allRuns = [baseFit, ...droppedDonors];
      const avgEffects = allRuns.map((r) => r.averagePostEffect).filter(Number.isFinite);
      const pctEffects = allRuns.map((r) => r.averagePostPctChange).filter(Number.isFinite);
      const cumEffects = allRuns.map((r) => r.cumulativePostEffect).filter(Number.isFinite);

      const minAvg = avgEffects.length ? Math.min(...avgEffects) : null;
      const maxAvg = avgEffects.length ? Math.max(...avgEffects) : null;
      const signFlipDetected = minAvg !== null && maxAvg !== null && minAvg < 0 && maxAvg > 0;

      const T = treated.length;
      const pointwiseEnvelope = [];
      for (let t = 0; t < T; t++) {
        const gVals = allRuns.map((r) => r.gaps[t]).filter((v) => v !== null && Number.isFinite(v));
        const sVals = allRuns.map((r) => r.synthetic[t]).filter((v) => v !== null && Number.isFinite(v));
        pointwiseEnvelope.push({
          index: t,
          baseGap: baseFit.gaps[t],
          minGap: gVals.length ? Math.min(...gVals) : null,
          maxGap: gVals.length ? Math.max(...gVals) : null,
          minSynthetic: sVals.length ? Math.min(...sVals) : null,
          maxSynthetic: sVals.length ? Math.max(...sVals) : null,
        });
      }

      return {
        baseFit,
        droppedCount: droppedDonors.length,
        droppedDonors,
        averagePostEffectEnvelope: minAvg !== null ? [minAvg, maxAvg] : null,
        averagePostPctEnvelope: pctEffects.length ? [Math.min(...pctEffects), Math.max(...pctEffects)] : null,
        cumulativePostEffectEnvelope: cumEffects.length ? [Math.min(...cumEffects), Math.max(...cumEffects)] : null,
        signFlipDetected,
        pointwiseEnvelope,
      };
    }

    // =========================================================================
    // 6. Callaway & Sant'Anna (2021) Staggered Difference-in-Differences
    // =========================================================================

    function comparePeriods(a, b) {
      if (typeof a === "number" && typeof b === "number") return a - b;
      const na = Number(a);
      const nb = Number(b);
      if (Number.isFinite(na) && Number.isFinite(nb) && String(a).trim() !== "" && String(b).trim() !== "") {
        return na - nb;
      }
      return String(a).localeCompare(String(b));
    }

    function isNeverTreatedCohort(c) {
      return (
        c === null ||
        c === undefined ||
        c === "" ||
        c === 0 ||
        c === "0" ||
        c === Infinity ||
        c === "never" ||
        c === "never_treated"
      );
    }

    /**
     * Callaway & Sant'Anna (2021) Staggered Event Study:
     *   - Cohort-time ATT(g, t) with e = -1 universal reference period
     *   - Clean control group: "never_treated" OR "not_yet_treated" (zero TWFE negative weights)
     *   - Dynamic event-time aggregation theta_es(e) across [minEventTime, maxEventTime]
     *   - Exact clustered influence-function SEs (+ small-cohort homoscedastic fallback when n_g = 1)
     *   - Deterministic Rademacher wild multiplier bootstrap pointwise & uniform sup-t bands
     *   - Randomization inference permutation p-value for overall post-treatment ATT
     *   - Joint pre-trend check over e < -1
     */
    function staggeredEventStudy({
      panel,
      unitKey = "unit",
      timeKey = "time",
      valueKey = "value",
      cohortKey = "cohort",
      controlGroup = "never_treated",
      minEventTime = -12,
      maxEventTime = 12,
      bootstrapReps = 199,
      riReps = 199,
      seed = 20261227,
      anticipation = 0,
    } = {}) {
      if (!Array.isArray(panel) || panel.length === 0) {
        throw new TypeError("panel must be a non-empty array of observation rows.");
      }
      if (controlGroup !== "never_treated" && controlGroup !== "not_yet_treated") {
        throw new RangeError('controlGroup must be "never_treated" or "not_yet_treated".');
      }

      // 1. Index all unique sorted periods and build unit-level lookup maps
      const timeSet = new Set();
      const unitMap = new Map();

      for (const row of panel) {
        if (!row || typeof row !== "object") continue;
        const u = row[unitKey];
        const t = row[timeKey];
        const val = Number(row[valueKey]);
        if (u === undefined || u === null || t === undefined || t === null || !Number.isFinite(val)) {
          continue;
        }
        const uKey = String(u);
        const tKey = typeof t === "number" ? t : String(t);
        timeSet.add(tKey);
        let uEntry = unitMap.get(uKey);
        if (!uEntry) {
          uEntry = {
            id: uKey,
            cohortRaw: row[cohortKey],
            values: new Map(),
          };
          unitMap.set(uKey, uEntry);
        }
        uEntry.values.set(tKey, val);
      }

      const times = Array.from(timeSet).sort(comparePeriods);
      const timeToIdx = new Map();
      times.forEach((t, i) => timeToIdx.set(t, i));

      // Resolve each unit's cohort period index (Infinity for never-treated)
      const units = [];
      const cohortSet = new Set();
      for (const u of unitMap.values()) {
        let gIdx = Infinity;
        if (!isNeverTreatedCohort(u.cohortRaw)) {
          const rawKey = typeof u.cohortRaw === "number" ? u.cohortRaw : String(u.cohortRaw);
          if (timeToIdx.has(rawKey)) {
            gIdx = timeToIdx.get(rawKey);
          } else {
            // Fallback: match stringified/numeric key
            const foundIdx = times.findIndex((t) => String(t) === String(u.cohortRaw));
            if (foundIdx >= 0) gIdx = foundIdx;
          }
        }
        const valByIdx = new Array(times.length).fill(NaN);
        for (const [tk, v] of u.values.entries()) {
          valByIdx[timeToIdx.get(tk)] = v;
        }
        if (Number.isFinite(gIdx)) cohortSet.add(gIdx);
        units.push({ id: u.id, gIdx, values: valByIdx });
      }

      const N = units.length;
      const cohorts = Array.from(cohortSet).sort((a, b) => a - b);
      if (cohorts.length === 0) {
        throw new RangeError("No treated cohorts found in panel.");
      }

      const neverTreatedCount = units.filter((u) => !Number.isFinite(u.gIdx)).length;
      if (controlGroup === "never_treated" && neverTreatedCount === 0) {
        throw new RangeError('controlGroup="never_treated" requires at least 1 never-treated unit.');
      }

      const ant = Math.max(0, Math.round(Number(anticipation || 0)));

      // Helper to evaluate full CS estimator for any unit cohort assignment array (reused for RI!)
      function evaluateCS(gIdxArr, computeIF = true) {
        const groupTime = [];
        const byEventTime = new Map();

        const cohortIndices = Array.from(new Set(gIdxArr.filter(Number.isFinite))).sort((a, b) => a - b);

        for (const gIdx of cohortIndices) {
          const baseIdx = gIdx - 1 - ant;
          if (baseIdx < 0 || baseIdx >= times.length) continue;

          for (let tIdx = 0; tIdx < times.length; tIdx++) {
            const e = tIdx - gIdx;
            if (e < minEventTime || e > maxEventTime) continue;

            if (e === -1 - ant) {
              // Universal reference period: ATT(g, g-1) === 0 by construction
              const treatedValid = [];
              for (let i = 0; i < N; i++) {
                if (gIdxArr[i] === gIdx && Number.isFinite(units[i].values[baseIdx])) {
                  treatedValid.push(i);
                }
              }
              if (treatedValid.length === 0) continue;
              const rec = {
                cohort: times[gIdx],
                cohortIdx: gIdx,
                time: times[tIdx],
                timeIdx: tIdx,
                eventTime: e,
                att: 0,
                se: 0,
                nTreated: treatedValid.length,
                nControl: 0,
                isReference: true,
                psi: computeIF ? new Float64Array(N) : null,
                smallCohortVarAdd: 0,
              };
              groupTime.push(rec);
              if (!byEventTime.has(e)) byEventTime.set(e, []);
              byEventTime.get(e).push(rec);
              continue;
            }

            // Collect valid treated units and valid clean control units observed at BOTH tIdx and baseIdx
            const treatedIdx = [];
            const treatedDiffs = [];
            const controlIdx = [];
            const controlDiffs = [];

            const controlCutoff = Math.max(tIdx, gIdx);
            for (let i = 0; i < N; i++) {
              const yT = units[i].values[tIdx];
              const yB = units[i].values[baseIdx];
              if (!Number.isFinite(yT) || !Number.isFinite(yB)) continue;
              const dY = yT - yB;
              if (gIdxArr[i] === gIdx) {
                treatedIdx.push(i);
                treatedDiffs.push(dY);
              } else if (
                controlGroup === "never_treated"
                  ? !Number.isFinite(gIdxArr[i])
                  : !Number.isFinite(gIdxArr[i]) || gIdxArr[i] > controlCutoff + ant
              ) {
                controlIdx.push(i);
                controlDiffs.push(dY);
              }
            }

            const nG = treatedIdx.length;
            const nC = controlIdx.length;
            if (nG === 0 || nC === 0) continue;

            const meanG = treatedDiffs.reduce((a, b) => a + b, 0) / nG;
            const meanC = controlDiffs.reduce((a, b) => a + b, 0) / nC;
            const att = meanG - meanC;

            let se = null;
            let psi = null;
            let smallCohortVarAdd = 0;

            if (computeIF) {
              psi = new Float64Array(N);
              const invNG = 1 / nG;
              const invNC = 1 / nC;
              let varG = 0;
              let varC = 0;

              for (let k = 0; k < nG; k++) {
                const dev = treatedDiffs[k] - meanG;
                varG += dev * dev;
                // Scaled influence so sum_i psi_i^2 = Var(att) directly (already includes 1/nG)
                psi[treatedIdx[k]] += invNG * dev;
              }
              for (let k = 0; k < nC; k++) {
                const dev = controlDiffs[k] - meanC;
                varC += dev * dev;
                psi[controlIdx[k]] -= invNC * dev;
              }

              const s2C = nC > 1 ? varC / (nC - 1) : 0;
              let vEst;
              if (nG > 1) {
                const s2G = varG / (nG - 1);
                vEst = s2G / nG + s2C / nC;
                // Finite-sample scaling on IF components to match exact Welch SE
                const gScale = Math.sqrt(nG / (nG - 1));
                const cScale = nC > 1 ? Math.sqrt(nC / (nC - 1)) : 1;
                for (let k = 0; k < nG; k++) psi[treatedIdx[k]] *= gScale;
                for (let k = 0; k < nC; k++) psi[controlIdx[k]] *= cScale;
              } else {
                // Single-unit cohort (nG = 1, e.g. 1 district per opening date):
                // Use homoscedastic control variance s2C * (1 + 1/nC) so SE is never falsely 0!
                smallCohortVarAdd = s2C;
                vEst = s2C * (1 + 1 / nC);
              }
              se = Math.sqrt(Math.max(0, vEst));
            }

            const rec = {
              cohort: times[gIdx],
              cohortIdx: gIdx,
              time: times[tIdx],
              timeIdx: tIdx,
              eventTime: e,
              att,
              se,
              nTreated: nG,
              nControl: nC,
              isReference: false,
              psi,
              smallCohortVarAdd,
            };
            groupTime.push(rec);
            if (!byEventTime.has(e)) byEventTime.set(e, []);
            byEventTime.get(e).push(rec);
          }
        }

        // Dynamic event-time aggregation theta_es(e) weighted by cohort size nG
        const eventTimes = Array.from(byEventTime.keys()).sort((a, b) => a - b);
        const dynamic = [];
        for (const e of eventTimes) {
          const cells = byEventTime.get(e);
          const totalNG = cells.reduce((s, c) => s + c.nTreated, 0);
          if (totalNG === 0) continue;

          let theta = 0;
          const psiE = computeIF ? new Float64Array(N) : null;
          let extraVar = 0;
          const isRef = cells.every((c) => c.isReference);

          for (const c of cells) {
            const w = c.nTreated / totalNG;
            theta += w * c.att;
            if (computeIF && c.psi) {
              for (let i = 0; i < N; i++) psiE[i] += w * c.psi[i];
              extraVar += w * w * (c.smallCohortVarAdd || 0);
            }
          }

          let se = 0;
          if (computeIF && !isRef) {
            let sumSq = extraVar;
            for (let i = 0; i < N; i++) sumSq += psiE[i] * psiE[i];
            se = Math.sqrt(Math.max(0, sumSq));
          }

          dynamic.push({
            eventTime: e,
            att: theta,
            se,
            nCohorts: cells.length,
            nTreatedTotal: totalNG,
            isReference: isRef,
            psi: psiE,
            extraVar,
          });
        }

        // Overall post-treatment dynamic average ATT across e >= 0
        const postDyn = dynamic.filter((d) => d.eventTime >= 0 && !d.isReference);
        let overallPostAtt = null;
        let overallPostSe = null;
        let overallPsi = computeIF ? new Float64Array(N) : null;
        let overallExtraVar = 0;
        if (postDyn.length > 0) {
          const K = postDyn.length;
          overallPostAtt = postDyn.reduce((s, d) => s + d.att, 0) / K;
          if (computeIF) {
            for (const d of postDyn) {
              for (let i = 0; i < N; i++) overallPsi[i] += d.psi[i] / K;
              overallExtraVar += d.extraVar / (K * K);
            }
            let sumSq = overallExtraVar;
            for (let i = 0; i < N; i++) sumSq += overallPsi[i] * overallPsi[i];
            overallPostSe = Math.sqrt(Math.max(0, sumSq));
          }
        }

        return { groupTime, dynamic, overallPostAtt, overallPostSe, overallPsi, overallExtraVar };
      }

      const baseGIdx = units.map((u) => u.gIdx);
      const main = evaluateCS(baseGIdx, true);

      // 2. Deterministic Rademacher Wild Multiplier Bootstrap for pointwise p-values & uniform sup-t bands
      const rng = createRng(seed);
      const B = Math.max(0, Math.round(Number(bootstrapReps ?? 199)));
      const nonRefDyn = main.dynamic.filter((d) => !d.isReference && d.se > 1e-12);
      const supTDraws = [];
      const dynBootExceed = new Map();
      for (const d of nonRefDyn) dynBootExceed.set(d.eventTime, 0);
      let overallBootExceed = 0;
      const overallAbsT =
        main.overallPostAtt !== null && main.overallPostSe > 1e-12
          ? Math.abs(main.overallPostAtt / main.overallPostSe)
          : null;

      if (B > 0 && nonRefDyn.length > 0) {
        const mult = new Float64Array(N);
        for (let b = 0; b < B; b++) {
          for (let i = 0; i < N; i++) mult[i] = rng() < 0.5 ? 1 : -1;
          let maxT = 0;
          for (const d of nonRefDyn) {
            let draw = 0;
            for (let i = 0; i < N; i++) draw += mult[i] * d.psi[i];
            // Gaussian perturbation for single-unit cohort extraVar (preserves exact tail mass)
            if (d.extraVar > 0) draw += normalDraw(rng) * Math.sqrt(d.extraVar);
            const tStar = Math.abs(draw) / d.se;
            if (tStar > maxT) maxT = tStar;
            if (tStar >= Math.abs(d.att / d.se) - 1e-12) {
              dynBootExceed.set(d.eventTime, dynBootExceed.get(d.eventTime) + 1);
            }
          }
          supTDraws.push(maxT);

          if (overallAbsT !== null && main.overallPsi) {
            let drawO = 0;
            for (let i = 0; i < N; i++) drawO += mult[i] * main.overallPsi[i];
            if (main.overallExtraVar > 0) drawO += normalDraw(rng) * Math.sqrt(main.overallExtraVar);
            const tStarO = Math.abs(drawO) / main.overallPostSe;
            if (tStarO >= overallAbsT - 1e-12) overallBootExceed += 1;
          }
        }
      }

      supTDraws.sort((a, b) => a - b);
      const uniformCrit95 = supTDraws.length > 0 ? Math.max(Z_95, quantile(supTDraws, 0.95)) : Z_95;

      // 3. Randomization Inference (permuting cohort vector across units)
      let riPValue = null;
      let riRepsActual = 0;
      const R = Math.max(0, Math.round(Number(riReps ?? 199)));
      if (R > 0 && main.overallPostAtt !== null && N >= 4) {
        const absObs = Math.abs(main.overallPostAtt);
        let geCount = 0;
        const perm = baseGIdx.slice();
        for (let r = 0; r < R; r++) {
          // Fisher-Yates shuffle
          for (let i = N - 1; i > 0; i--) {
            const j = Math.floor(rng() * (i + 1));
            const tmp = perm[i];
            perm[i] = perm[j];
            perm[j] = tmp;
          }
          const pRes = evaluateCS(perm, false);
          if (pRes.overallPostAtt !== null && Number.isFinite(pRes.overallPostAtt)) {
            riRepsActual += 1;
            if (Math.abs(pRes.overallPostAtt) >= absObs - 1e-12) geCount += 1;
          }
        }
        if (riRepsActual > 0) {
          riPValue = (1 + geCount) / (riRepsActual + 1);
        }
      }

      // 4. Joint Pre-Trend Test over all pre-treatment horizons e < -1 - ant
      const preDyn = main.dynamic.filter((d) => d.eventTime < -1 - ant && !d.isReference);
      let preMaxAbsT = 0;
      let preMeanAbsAtt = 0;
      let preJointPValue = null;
      if (preDyn.length > 0) {
        for (const d of preDyn) {
          preMeanAbsAtt += Math.abs(d.att);
          if (d.se > 1e-12) {
            const tVal = Math.abs(d.att / d.se);
            if (tVal > preMaxAbsT) preMaxAbsT = tVal;
          }
        }
        preMeanAbsAtt /= preDyn.length;

        // Multiplier bootstrap joint sup-t p-value strictly over pre-treatment horizons
        if (B > 0 && preDyn.some((d) => d.se > 1e-12)) {
          const validPreDyn = preDyn.filter((d) => d.se > 1e-12);
          let preExceed = 0;
          const mult = new Float64Array(N);
          for (let b = 0; b < B; b++) {
            for (let i = 0; i < N; i++) mult[i] = rng() < 0.5 ? 1 : -1;
            let maxTPre = 0;
            for (const d of validPreDyn) {
              let draw = 0;
              for (let i = 0; i < N; i++) draw += mult[i] * d.psi[i];
              if (d.extraVar > 0) draw += normalDraw(rng) * Math.sqrt(d.extraVar);
              const tStar = Math.abs(draw) / d.se;
              if (tStar > maxTPre) maxTPre = tStar;
            }
            if (maxTPre >= preMaxAbsT - 1e-12) preExceed += 1;
          }
          preJointPValue = (1 + preExceed) / (B + 1);
        } else {
          // Bonferroni bound fallback
          const minP = Math.min(
            ...preDyn.map((d) => (d.se > 1e-12 ? normalTwoSidedP(d.att / d.se) : 1))
          );
          preJointPValue = Math.min(1, minP * preDyn.length);
        }
      }

      // Format clean outputs (strip heavy Float64Array influence vectors)
      const groupTimeOut = main.groupTime.map((g) => ({
        cohort: g.cohort,
        time: g.time,
        eventTime: g.eventTime,
        att: g.att,
        se: g.se,
        ci95: g.se !== null ? [g.att - Z_95 * g.se, g.att + Z_95 * g.se] : null,
        pValue: g.isReference ? null : g.se > 1e-12 ? normalTwoSidedP(g.att / g.se) : null,
        nTreated: g.nTreated,
        nControl: g.nControl,
        isReference: g.isReference,
      }));

      const dynamicOut = main.dynamic.map((d) => {
        const analyticP = d.isReference ? null : d.se > 1e-12 ? normalTwoSidedP(d.att / d.se) : null;
        const bootP =
          !d.isReference && B > 0 && dynBootExceed.has(d.eventTime)
            ? (1 + dynBootExceed.get(d.eventTime)) / (B + 1)
            : null;
        return {
          eventTime: d.eventTime,
          att: d.att,
          se: d.se,
          ci95: [d.att - Z_95 * d.se, d.att + Z_95 * d.se],
          uniformCi95: [d.att - uniformCrit95 * d.se, d.att + uniformCrit95 * d.se],
          pValue: analyticP,
          bootstrapPValue: bootP,
          nCohorts: d.nCohorts,
          nTreatedTotal: d.nTreatedTotal,
          isReference: d.isReference,
        };
      });

      const overallAnalyticP =
        main.overallPostAtt !== null && main.overallPostSe > 1e-12
          ? normalTwoSidedP(main.overallPostAtt / main.overallPostSe)
          : null;
      const overallBootP =
        overallAbsT !== null && B > 0 ? (1 + overallBootExceed) / (B + 1) : null;

      return {
        method: "Callaway-Sant'Anna (2021) Staggered DiD",
        controlGroup,
        referenceEventTime: -1 - ant,
        nUnits: N,
        nTreatedUnits: units.filter((u) => Number.isFinite(u.gIdx)).length,
        nNeverTreatedUnits: neverTreatedCount,
        cohorts: cohorts.map((idx) => times[idx]),
        timesCount: times.length,
        uniformCriticalValue95: uniformCrit95,
        groupTime: groupTimeOut,
        dynamic: dynamicOut,
        overallPost: {
          att: main.overallPostAtt,
          se: main.overallPostSe,
          ci95:
            main.overallPostAtt !== null && main.overallPostSe !== null
              ? [main.overallPostAtt - Z_95 * main.overallPostSe, main.overallPostAtt + Z_95 * main.overallPostSe]
              : null,
          pValue: overallAnalyticP,
          bootstrapPValue: overallBootP,
          randomizationInferencePValue: riPValue,
          riReps: riRepsActual,
        },
        pretrend: {
          nPrePeriods: preDyn.length,
          maxAbsT: preDyn.length ? preMaxAbsT : null,
          meanAbsAtt: preDyn.length ? preMeanAbsAtt : null,
          jointPValue: preJointPValue,
          pass: preJointPValue === null ? null : preJointPValue >= 0.05,
        },
      };
    }

    return {
      VERSION,
      projectToSimplex,
      fitSyntheticControl,
      inSpacePlaceboTest,
      inTimePlaceboTest,
      leaveOneDonorOut,
      staggeredEventStudy,
    };
  }
);

// Static named-export bindings for Node ESM `import { ... } from './synthetic_control.js'`
if (typeof exports === "object" && typeof module === "object" && module.exports) {
  exports.VERSION = module.exports.VERSION;
  exports.projectToSimplex = module.exports.projectToSimplex;
  exports.fitSyntheticControl = module.exports.fitSyntheticControl;
  exports.inSpacePlaceboTest = module.exports.inSpacePlaceboTest;
  exports.inTimePlaceboTest = module.exports.inTimePlaceboTest;
  exports.leaveOneDonorOut = module.exports.leaveOneDonorOut;
  exports.staggeredEventStudy = module.exports.staggeredEventStudy;
}
