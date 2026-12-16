/**
 * @title Kosply dev seed
 * @notice Inserts minimal dev data: buyer, verified seller, products.
 * @dev DEV ONLY. Refuses to run against production or against a database whose
 * @dev name is not an explicit dev/test target. It previously had no guard at
 * @dev all, so `npm run seed` with a production DATABASE_URL published three
 * @dev ACTIVE listings plus a real SUPER_ADMIN into the live marketplace.
 * @dev The marketplace fixtures use plain SHA-256 markers, NOT real credentials
 * @dev (bcrypt.compare against them always fails, so they are not loginable).
 * @dev Bootstrap admin passwords DO come from the environment, are length
 * @dev checked, and now genuinely rotate on re-run.
 */
const crypto = require('node:crypto');
const db = require('../src/db');

/** @dev Only these database names may be seeded. */
const ALLOWED_DATABASES = ['kosply_dev', 'kosply_test', 'test'];
const MIN_ADMIN_PASSWORD = 12;

/**
 * @notice Refuse to seed anything that is not obviously a dev database.
 * @return {string} The database name.
 * @throws {Error} When the target looks like production.
 */
const assertDevDatabase = () => {
  const url = process.env.DATABASE_URL || '';
  let name = '';
  try {
    name = new URL(url).pathname.replace(/^\//, '');
  } catch {
    throw new Error('DATABASE_URL is missing or unparseable; refusing to seed');
  }
  // NODE_ENV=production is the hard gate: no override flag bypasses it, so a
  // stray env var in a deploy script cannot publish fixtures into production.
  if (process.env.NODE_ENV === 'production') {
    throw new Error('refusing to seed with NODE_ENV=production');
  }
  if (process.env.ALLOW_PRODUCTION_SEED === '1') {
    console.warn(`[seed] ALLOW_PRODUCTION_SEED=1 set, seeding ${name} anyway`);
    return name;
  }
  if (!ALLOWED_DATABASES.includes(name)) {
    throw new Error(
      `refusing to seed database "${name}" (allowed: ${ALLOWED_DATABASES.join(', ')}). ` +
        'Set ALLOW_PRODUCTION_SEED=1 if this really is a throwaway database.'
    );
  }
  return name;
};

/**
 * @notice Derive a username from an email local part, uniquely.
 * @dev The seed hardcoded `username: 'root'`, so seeding a second super admin
 * @dev aborted the whole run on a unique violation *after* it had already
 * @dev committed the dev fixtures.
 * @param {string} email Bootstrap admin email.
 * @param {string} role Role slug, used as a suffix.
 * @return {Promise<string>} A free username.
 */
const uniqueUsername = async (email, role) => {
  const base = (email.split('@')[0] || 'admin').replace(/[^a-zA-Z0-9._-]/g, '').slice(0, 20) || 'admin';
  for (let i = 0; i < 5; i += 1) {
    const candidate = i === 0 ? base : `${base}-${role}-${i}`;
    const taken = await db.selectOne('users', { where: { username: candidate }, columns: ['id'] });
    if (!taken) return candidate;
  }
  return `${base}-${role}-${crypto.randomBytes(3).toString('hex')}`;
};

const devHash = (label) => crypto.createHash('sha256').update(`dev-only:${label}`).digest('hex');

const run = async () => {
  const database = assertDevDatabase();
  console.log(`[seed] target database = ${database}`);

  // Every fixture is an upsert on its natural key with an empty update, so
  // re-running is a no-op rather than a duplicate-key failure.
  const buyer = await db.upsert(
    'users',
    {
      email: 'buyer.dev@kosply.test',
      username: 'buyerdev',
      name: 'Buyer Dev',
      passwordHash: devHash('buyer'),
      universitas: 'Universitas Negeri Malang',
      programStudi: 'Pendidikan Ekonomi',
      role: 'BUYER',
    },
    {
      where: { email: 'buyer.dev@kosply.test' },
      update: { universitas: 'Universitas Negeri Malang', programStudi: 'Pendidikan Ekonomi' },
    }
  );

  const seller = await db.upsert(
    'users',
    {
      email: 'seller.dev@kosply.test',
      username: 'sellerdev',
      name: 'Bayu Saputra',
      passwordHash: devHash('seller'),
      universitas: 'Universitas Brawijaya',
      programStudi: 'Teknik Elektro',
      role: 'SELLER',
      bio: 'Lapak second kampus: elektronik dan buku. COD sekitar UB.',
    },
    {
      where: { email: 'seller.dev@kosply.test' },
      update: { name: 'Bayu Saputra', universitas: 'Universitas Brawijaya', programStudi: 'Teknik Elektro', bio: 'Lapak second kampus: elektronik dan buku. COD sekitar UB.' },
    }
  );

  const { ktmUrl } = require('../../../seed/demo-docs');
  const sellerCard = {
    namaLengkap: 'Bayu Saputra',
    nim: '215060300111027',
    universitas: 'Universitas Brawijaya',
    programStudi: 'Teknik Elektro',
  };
  await db.upsert(
    'seller_verifications',
    {
      userId: seller.id,
      ...sellerCard,
      ktmImageUrl: ktmUrl('sellerdev', sellerCard),
      status: 'APPROVED',
      isActive: true,
      action: 'APPROVE',
    },
    {
      where: { userId: seller.id },
      update: { ...sellerCard, ktmImageUrl: ktmUrl('sellerdev', sellerCard) },
    }
  );

  // Located in Malang with real photos, like the catalog in seed/catalog.js.
  const { installPhotos, photoUrl } = require('../../../seed/catalog');
  installPhotos(['kipas-angin-meja', 'buku-kalkulus', 'meja-lipat']);
  const products = [
    { title: 'Kipas angin second', description: 'Kipas angin second, anginnya masih kencang dan dingin. Tiga kecepatan normal semua, tidak berisik. Minus dus karena sudah dibuang. Cocok untuk kamar kos yang panas. Bisa dicoba dulu saat COD di sekitar UB.', price: 150000, stock: 2, category: 'Peralatan Kos', latitude: -7.9531, longitude: 112.6122, locationLabel: 'Kos daerah UB, Ketawanggede, Malang', imageUrls: [photoUrl('kipas-angin-meja')] },
    { title: 'Buku kalkulus bekas', description: 'Buku kalkulus bekas untuk mata kuliah Kalkulus 1 dan 2. Ada coretan pensil sedikit di bab 1, sisanya bersih dan semua halaman lengkap. Jilid masih kuat. Bisa sekalian tanya-tanya materi kalau ketemu di sekitar UM.', price: 45000, stock: 1, category: 'Buku', latitude: -7.9618, longitude: 112.6181, locationLabel: 'Sumbersari dekat UM, Malang', imageUrls: [photoUrl('buku-kalkulus')] },
    { title: 'Meja lipat kos', description: 'Meja lipat untuk kamar kos, kakinya kokoh dan tidak goyang. Engsel lipat normal, gampang disimpan di balik lemari. Muat laptop dan buku. Ada sedikit lecet di permukaan, tidak mengganggu. Ambil di sekitar Tlogomas.', price: 120000, stock: 1, category: 'Furnitur', latitude: -7.9221, longitude: 112.5988, locationLabel: 'Tlogomas dekat UMM, Malang', imageUrls: [photoUrl('meja-lipat')] },
  ];
  for (const [i, p] of products.entries()) {
    const id = `dev-product-${i + 1}`;
    await db.upsert('products', { id, sellerId: seller.id, ...p }, { where: { id }, update: p });
  }

  // FAQ fixtures mirror the app's Help desk copy, so a fresh dev database
  // renders the real support flow instead of an empty accordion.
  // Each answer points at the feature that actually handles the problem:
  // the Laporkan sheet for a bad product or seller, a ticket for account,
  // verification or app problems, and nothing at all for a chat that simply
  // went quiet (no money moves through Kosply, so there is nothing to claim).
  const helpTopics = [
    {
      title: 'Laporan atau ticket, pakai yang mana?',
      answer:
        'Laporan untuk produk atau penjual yang bermasalah: penipuan, barang palsu, ' +
        'harga menyesatkan, konten tidak pantas, atau spam. Tekan tombol laporkan di ' +
        'halaman produk atau profil penjual. Ticket untuk masalah akunmu sendiri, ' +
        'verifikasi KTM, atau bug aplikasi, lewat Contact support.',
    },
    {
      title: 'Penjual tidak membalas chat',
      answer:
        'Penjual tidak wajib membalas, dan selama belum ada pembayaran tidak ada yang ' +
        'dirugikan, jadi ini tidak perlu dilaporkan. Tunggu sebentar atau cari listing ' +
        'serupa. Jangan bayar apa pun sebelum janjian dan cek barang langsung.',
    },
    {
      title: 'Barang tidak sesuai foto atau deskripsi',
      answer:
        'Cek barang saat ketemu dan jangan bayar kalau beda dari listing. Kalau ' +
        'listingnya memang menyesatkan, tekan tombol laporkan di halaman produk dan ' +
        'pilih "Barang tidak sesuai".',
    },
    {
      title: 'Pembayaran dan COD',
      answer:
        'Kosply tidak memproses pembayaran. Bayar langsung saat ketemu di kampus, ' +
        'setelah barang dicek. Jangan transfer duluan ke siapa pun.',
    },
    {
      title: 'Ketemuan batal',
      answer:
        'Atur ulang waktu dan tempat lewat chat. Karena tidak ada uang yang ditahan ' +
        'aplikasi, pembatalan tidak perlu dilaporkan.',
    },
    {
      title: 'Kena tipu atau melihat penipuan',
      answer:
        'Hentikan pembayaran, simpan bukti chat dan foto, lalu tekan tombol laporkan ' +
        'di halaman produk atau profil penjual dan pilih "Penipuan". Admin akan ' +
        'meninjau dan bisa menurunkan listing atau memblokir akun.',
    },
    {
      title: 'Cara jadi penjual (verifikasi KTM)',
      answer:
        'Buka tab Jual, tekan Verifikasi, lalu foto KTM dan isi NIM (8 sampai 15 ' +
        'digit). Admin meninjau pengajuanmu. Kalau lama atau ditolak tanpa alasan ' +
        'jelas, buat ticket dengan kategori Verifikasi KTM.',
    },
    {
      title: 'Akun dan login',
      answer:
        'Lupa password? Tekan Forgot password di layar login, kode dikirim ke ' +
        'emailmu. Bisa juga masuk dengan Google. Kalau tetap tidak bisa, buat ticket ' +
        'dengan kategori Akun dan login.',
    },
  ];
  for (const [i, topic] of helpTopics.entries()) {
    const id = `dev-help-${i + 1}`;
    await db.upsert(
      'help_topics',
      { id, sortOrder: i, ...topic },
      { where: { id }, update: { title: topic.title, answer: topic.answer, sortOrder: i } }
    );
  }
  // Older seeds had a different topic list; drop rows the list no longer has.
  const staleTopics = await db.selectMany('help_topics', { columns: ['id'] });
  for (const row of staleTopics) {
    const n = Number(String(row.id).replace('dev-help-', ''));
    if (String(row.id).startsWith('dev-help-') && n > helpTopics.length) {
      await db.remove('help_topics', { where: { id: row.id } });
    }
  }

  // Same rows as migration 20261118120000_add_product_categories. Re-seeding
  // refreshes names without inventing a second id for a name that is unique.
  const categories = [
    ['cat-elektronik', 'Elektronik'],
    ['cat-buku', 'Buku'],
    ['cat-peralatan-kos', 'Peralatan Kos'],
    ['cat-olahraga', 'Olahraga'],
    ['cat-pakaian', 'Pakaian'],
    ['cat-furnitur', 'Furnitur'],
    ['cat-alat-tulis', 'Alat Tulis'],
    ['cat-kecantikan', 'Kecantikan'],
    ['cat-hobi', 'Hobi'],
    ['cat-lainnya', 'Lainnya'],
  ];
  for (const [i, [id, name]] of categories.entries()) {
    await db.upsert(
      'product_categories',
      { id, name, sortOrder: i, isActive: true },
      { where: { id }, update: { name, sortOrder: i, isActive: true } }
    );
  }

  console.log(
    `[seed] buyer=${buyer.id} seller=${seller.id} products=3 helpTopics=${helpTopics.length} categories=${categories.length}`
  );

  if (process.env.ADMIN_SEED_EMAIL && process.env.ADMIN_SEED_PASSWORD) {
    const bcrypt = require('bcryptjs');
    const password = process.env.ADMIN_SEED_PASSWORD;
    if (password.length < MIN_ADMIN_PASSWORD) {
      throw new Error(`ADMIN_SEED_PASSWORD must be at least ${MIN_ADMIN_PASSWORD} characters`);
    }
    const email = process.env.ADMIN_SEED_EMAIL.toLowerCase();
    const passwordHash = await bcrypt.hash(password, 12);
    // `update: {}` meant re-seeding with a new password silently kept the old
    // one, so a leaked dashboard credential could never be rotated.
    const admin = await db.upsert(
      'admins',
      { email, name: 'Dev Admin', passwordHash },
      { where: { email }, update: { passwordHash } }
    );
    console.log(`[seed] admin=${admin.id} (from ADMIN_SEED_EMAIL, password rotated)`);
  }

  if (process.env.SUPERADMIN_SEED_EMAIL && process.env.SUPERADMIN_SEED_PASSWORD) {
    const bcrypt = require('bcryptjs');
    const email = process.env.SUPERADMIN_SEED_EMAIL.toLowerCase();
    const password = process.env.SUPERADMIN_SEED_PASSWORD;
    if (password.length < MIN_ADMIN_PASSWORD) {
      throw new Error(`SUPERADMIN_SEED_PASSWORD must be at least ${MIN_ADMIN_PASSWORD} characters`);
    }
    const passwordHash = await bcrypt.hash(password, 12);
    const existing = await db.selectOne('users', { where: { email }, columns: ['id', 'username'] });
    const root = await db.upsert(
      'users',
      {
        email,
        // Reusing the existing username keeps the id stable across re-runs.
        username: existing ? existing.username : await uniqueUsername(email, 'root'),
        name: 'Super Admin',
        passwordHash,
        universitas: 'Kosply',
        programStudi: 'Ops',
        role: 'SUPER_ADMIN',
      },
      { where: { email }, update: { passwordHash } }
    );
    // Keep the dashboard store in sync, so `/api/admin/login` accepts the same
    // credentials that `POST /api/admin/users` provisions.
    await db.upsert(
      'admins',
      { email, name: 'Super Admin', passwordHash },
      { where: { email }, update: { passwordHash } }
    );
    console.log(`[seed] super-admin=${root.id} (from SUPERADMIN_SEED_EMAIL, password rotated)`);
  }
};

run()
  .catch((err) => {
    console.error(err);
    process.exitCode = 1;
  })
  .finally(() => db.close());
