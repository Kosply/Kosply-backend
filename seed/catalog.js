/**
 * @title Malang catalog seed
 * @notice Upserts the 8 Malang student sellers and their 32 listings from
 * @notice `catalog.data.js`, each listing with a real photo served from `/uploads`.
 * @dev Photos live in `seed/assets/products/<slug>.jpg` (fetch them with
 * @dev `node scripts/seed/fetch-product-photos.js`). They are copied into the
 * @dev upload directory as `seed-<slug>.jpg`, a fixed name, so re-running the
 * @dev seed overwrites the same file and the same row instead of adding more.
 * @dev Image URLs use PUBLIC_BASE_URL, or http://127.0.0.1:3500: a phone on
 * @dev `adb reverse tcp:3500 tcp:3500` and the dashboard on this PC both load it.
 */
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

const { uploadDir, PUBLIC_PREFIX } = require('../lib/server/services/uploads/upload.service');
const { MALANG_SPOTS, SELLERS, PRODUCTS, AVATAR_USERNAMES } = require('./catalog.data');
const { ktmUrl } = require('./demo-docs');

const ASSET_DIR = path.join(__dirname, 'assets', 'products');
const AVATAR_DIR = path.join(__dirname, 'assets', 'avatars');

/**
 * @dev Same non-loginable marker as `dashboard.js`: a SHA-256 string that
 * @dev bcrypt.compare always rejects, so seeded sellers cannot sign in.
 */
const markerHash = (label) => crypto.createHash('sha256').update(`seed-demo:${label}`).digest('hex');

const publicBase = () =>
  (process.env.PUBLIC_BASE_URL || 'http://127.0.0.1:3500').trim().replace(/\/$/, '');

/**
 * @notice Public URL of a seed photo.
 * @param {string} slug Asset name without extension.
 * @return {string} Absolute image URL.
 */
const photoUrl = (slug) => `${publicBase()}${PUBLIC_PREFIX}/seed-${slug}.jpg`;

/**
 * @notice Copy seed photos into the upload directory.
 * @param {string[]} slugs Asset names without extension.
 * @return {string[]} The slugs whose asset file is missing.
 */
const installPhotos = (slugs) => {
  const dir = uploadDir();
  fs.mkdirSync(dir, { recursive: true });
  const missing = [];
  for (const slug of slugs) {
    const source = path.join(ASSET_DIR, `${slug}.jpg`);
    if (!fs.existsSync(source)) {
      missing.push(slug);
      continue;
    }
    fs.copyFileSync(source, path.join(dir, `seed-${slug}.jpg`));
  }
  return missing;
};

/**
 * @notice Give every seller in AVATAR_USERNAMES its profile picture.
 * @dev Copies `assets/avatars/<username>.png` to `/uploads/seed-avatar-<username>.png`
 * @dev and points `users.photo` at it. A seller absent from the database or
 * @dev without an asset is skipped.
 * @param {object} db Data-layer handle.
 * @return {Promise<number>} Sellers given a picture.
 */
const seedAvatars = async (db) => {
  const dir = uploadDir();
  fs.mkdirSync(dir, { recursive: true });
  let count = 0;
  for (const username of AVATAR_USERNAMES) {
    const source = path.join(AVATAR_DIR, `${username}.png`);
    if (!fs.existsSync(source)) continue;
    const user = await db.selectOne('users', { where: { username }, columns: ['id'] });
    if (!user) continue;
    fs.copyFileSync(source, path.join(dir, `seed-avatar-${username}.png`));
    await db.updateMany('users', { photo: `${publicBase()}${PUBLIC_PREFIX}/seed-avatar-${username}.png` }, { where: { id: user.id } });
    count += 1;
  }
  return count;
};

/**
 * @notice A seller's campus spot, nudged per listing so pins do not overlap.
 * @param {string} key Key into MALANG_SPOTS.
 * @param {number} i Listing index.
 * @return {{ latitude: number, longitude: number, locationLabel: string }}
 */
const spotFor = (key, i) => {
  const spot = MALANG_SPOTS[key];
  // Deterministic offset of up to ~300 m, so a re-run keeps the same pins.
  const nudge = (k) => (((i * 7919 + k * 104729) % 600) - 300) / 111000;
  return {
    latitude: Number((spot.lat + nudge(1)).toFixed(5)),
    longitude: Number((spot.lng + nudge(2)).toFixed(5)),
    locationLabel: spot.label,
  };
};

/**
 * @notice Upsert the Malang catalog.
 * @param {object} db Data-layer handle.
 * @return {Promise<object>} Row counts for the run summary.
 */
const seedCatalog = async (db) => {
  /** @type {Record<string, { id: string, spot: string }>} username -> seller */
  const sellers = {};
  for (const s of SELLERS) {
    const profile = {
      name: s.name,
      universitas: s.universitas,
      programStudi: s.programStudi,
      bio: s.bio,
      role: 'SELLER',
      isActive: true,
    };
    const user = await db.upsert(
      'users',
      { email: s.email, username: s.username, passwordHash: markerHash(s.email), ...profile },
      { where: { email: s.email }, update: profile }
    );
    // Selling needs the SELLER role and an APPROVED, active verification.
    const verification = {
      namaLengkap: s.name,
      nim: s.nim,
      universitas: s.universitas,
      programStudi: s.programStudi,
      ktmImageUrl: ktmUrl(s.username, { namaLengkap: s.name, nim: s.nim, universitas: s.universitas, programStudi: s.programStudi }),
      status: 'APPROVED',
      isActive: true,
      action: 'APPROVE',
      actionNote: 'KTM dan NIM cocok.',
      reviewedAt: new Date(),
    };
    await db.upsert(
      'seller_verifications',
      { userId: user.id, ...verification },
      { where: { userId: user.id }, update: verification }
    );
    sellers[s.username] = { id: user.id, spot: s.spot };
  }

  const missing = installPhotos(PRODUCTS.map((p) => p.slug));
  if (missing.length) {
    console.warn(`[seed] catalog photos missing (listed without a photo): ${missing.join(', ')}`);
  }

  for (const [i, p] of PRODUCTS.entries()) {
    const id = `seed-catalog-${p.slug}`;
    const seller = sellers[p.seller];
    if (!seller) throw new Error(`catalog product ${p.slug} names unknown seller ${p.seller}`);
    const where = spotFor(seller.spot, i);
    const row = {
      sellerId: seller.id,
      title: p.title,
      description: p.description,
      price: p.price,
      stock: 1,
      category: p.category,
      status: 'ACTIVE',
      imageUrls: missing.includes(p.slug) ? [] : [photoUrl(p.slug)],
      ...where,
    };
    // `update` makes a re-run refresh an existing row instead of skipping it.
    await db.upsert('products', { id, ...row }, { where: { id }, update: row });
  }
  const sellerAvatars = await seedAvatars(db);
  return { sellerAvatars, catalogSellers: SELLERS.length, catalogProducts: PRODUCTS.length, catalogPhotosMissing: missing.length };
};

module.exports = { seedCatalog, installPhotos, photoUrl, spotFor };
