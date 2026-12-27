#!/usr/bin/env node
// Offline reviewer helper only. Never invoked by the Worker, browser or CI.
import {registry} from './intake.js';
import {digest,parseListing} from './intake-parse.js';

async function main() {
  const [slug,key,...extra]=process.argv.slice(2);
  const source=registry.forces.find(f=>f.slug===slug && f.enabled);
  if (!source || extra.length || key && !/^[a-f0-9]{64}$/.test(key) || process.stdin.isTTY)
    throw Error('Use node infra/worker/src/intake-resolve.js <enabled-slug> [key] < local-feed.xml');
  if (key && process.env.CI) throw Error('Do not resolve article links in CI.');
  let size=0;
  const parts=[];
  for await (const chunk of process.stdin) {
    if ((size+=chunk.length)>2097152) throw Error('Input exceeds the listing limit.');
    parts.push(chunk);
  }
  let found=false;
  for (const row of parseListing(source,Buffer.concat(parts).toString('utf8'))) {
    const hash=await digest(row.url);
    if (!key) console.log(hash);
    else if (key===hash) {
      console.log(row.url);
      found=true;
    }
  }
  if (key && !found) throw Error('Link no longer in this input. Leave unverified.');
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
