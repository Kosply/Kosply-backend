#!/usr/bin/env node
/**
 * @title Fetch catalog seed photos
 * @notice Downloads one openly licensed photo per product in
 * @notice `seed/catalog.data.js` into `seed/assets/products/<slug>.jpg`, and
 * @notice records the creator and licence in `seed/assets/products/CREDITS.json`.
 * @notice Also fetches seller avatars (DiceBear Notionists, CC0) into
 * @notice `seed/assets/avatars/<username>.png`.
 * @dev Source is Openverse (Creative Commons search, no API key). Only licences
 * @dev that allow reuse are requested. Existing files are kept, so re-running
 * @dev only fills gaps; pass `--force` to fetch every photo again.
 * @dev Usage, from the repo root: `node scripts/seed/fetch-product-photos.js`
 * @dev Re-pick some photos: `--only=slug-a,slug-b`.
 */
const fs = require('node:fs');
const path = require('node:path');

const { PRODUCTS, EXTRA_PHOTOS, AVATAR_USERNAMES, AVATAR_SEEDS } = require('../../seed/catalog.data');

const OUT_DIR = path.join(__dirname, '../../seed/assets/products');
const CREDITS = path.join(OUT_DIR, 'CREDITS.json');
const AVATAR_DIR = path.join(__dirname, '../../seed/assets/avatars');
const AVATAR_API = 'https://api.dicebear.com/9.x/notionists/png';
const API = 'https://api.openverse.org/v1/images/';
const HEADERS = { 'user-agent': 'kosply-seed/1.0' };
const MAX_BYTES = 2 * 1024 * 1024;
const force = process.argv.includes('--force');
const onlyArg = process.argv.find((a) => a.startsWith('--only='));
const only = onlyArg ? new Set(onlyArg.slice('--only='.length).split(',')) : null;

const isJpeg = (buf) => buf.length > 3 && buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * @dev Candidates for one query: JPEGs of a usable size whose title or tags
 * @dev name every word of `query`. Openverse ranks loosely, so without this
 * @dev "white sneakers" returned a fairground ride.
 */
const search = async (query) => {
  const words = query.toLowerCase().split(/\s+/);
  const hits = [];
  // Anonymous callers get at most 20 per page; read two pages for more choice.
  for (const page of ['1', '2']) {
    const url = new URL(API);
    url.search = new URLSearchParams({
      q: query,
      license_type: 'commercial',
      mature: 'false',
      page_size: '20',
      page,
    }).toString();
    let res = await fetch(url, { headers: HEADERS });
    for (let retry = 0; res.status === 429 && retry < 4; retry += 1) {
      await sleep(15000 * (retry + 1)); // Openverse throttles bursts; back off.
      res = await fetch(url, { headers: HEADERS });
    }
    if (!res.ok) throw new Error(`search ${res.status}`);
    const body = await res.json();
    hits.push(...(body.results || []));
    await sleep(1500);
  }
  return hits.filter((r) => {
    if (!r.url || !/\.jpe?g($|\?)/i.test(r.url)) return false;
    if ((r.width || 0) < 500 || (r.width || 0) > 2400) return false;
    const text = [r.title, ...(r.tags || []).map((t) => t.name)].join(' ').toLowerCase();
    return words.every((w) => text.includes(w));
  });
};

const download = async (url) => {
  const res = await fetch(url, { headers: HEADERS, redirect: 'follow' });
  if (!res.ok) throw new Error(`download ${res.status}`);
  const buf = Buffer.from(await res.arrayBuffer());
  if (!isJpeg(buf)) throw new Error('not a JPEG');
  if (buf.length > MAX_BYTES) throw new Error('too large');
  return buf;
};

/**
 * @notice Seller profile pictures: DiceBear Notionists illustrations (CC0),
 * @notice one per username, seeded by the username so each stays the same.
 * @return {Promise<string[]>} Usernames whose avatar could not be fetched.
 */
const fetchAvatars = async () => {
  fs.mkdirSync(AVATAR_DIR, { recursive: true });
  const failed = [];
  for (const username of AVATAR_USERNAMES) {
    const file = path.join(AVATAR_DIR, `${username}.png`);
    if (!force && fs.existsSync(file)) continue;
    const url = `${AVATAR_API}?${new URLSearchParams({ seed: AVATAR_SEEDS[username] || username, size: '256', backgroundColor: 'b6e3f4,c0aede,d1d4f9,ffd5dc,ffdfbf' })}`;
    try {
      const res = await fetch(url, { headers: HEADERS });
      const buf = Buffer.from(await res.arrayBuffer());
      if (!res.ok || buf.subarray(1, 4).toString('latin1') !== 'PNG') throw new Error(`avatar ${res.status}`);
      fs.writeFileSync(file, buf);
      console.log(`[photos] avatar ${username}`);
    } catch (err) {
      console.error(`[photos] avatar ${username}: ${err.message}`);
      failed.push(username);
    }
  }
  return failed;
};

const main = async () => {
  const avatarsFailed = only ? [] : await fetchAvatars();
  if (avatarsFailed.length) process.exitCode = 1;
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const credits = fs.existsSync(CREDITS) ? JSON.parse(fs.readFileSync(CREDITS, 'utf8')) : {};
  let fetched = 0;
  const missing = [];
  for (const product of [...PRODUCTS, ...EXTRA_PHOTOS]) {
    const file = path.join(OUT_DIR, `${product.slug}.jpg`);
    if (only && !only.has(product.slug)) continue;
    if (!only && !force && fs.existsSync(file)) continue;
    let saved = false;
    try {
      for (const hit of await search(product.query)) {
        try {
          fs.writeFileSync(file, await download(hit.url));
          credits[product.slug] = {
            title: hit.title,
            creator: hit.creator,
            license: `CC ${String(hit.license).toUpperCase()} ${hit.license_version || ''}`.trim(),
            source: hit.foreign_landing_url,
            file: hit.url,
          };
          saved = true;
          break;
        } catch {
          // Dead link or wrong type: try the next candidate.
        }
      }
    } catch (err) {
      console.error(`[photos] ${product.slug}: ${err.message}`);
    }
    if (saved) {
      fetched += 1;
      console.log(`[photos] ${product.slug} <- ${credits[product.slug].creator} (${credits[product.slug].license})`);
    } else {
      missing.push(product.slug);
    }
    await sleep(1500); // Stay inside Openverse's anonymous rate limit.
  }
  fs.writeFileSync(CREDITS, `${JSON.stringify(credits, null, 2)}\n`);
  console.log(`[photos] fetched ${fetched}, missing ${missing.length}${missing.length ? `: ${missing.join(', ')}` : ''}`);
  if (missing.length) process.exitCode = 1;
};

main();
