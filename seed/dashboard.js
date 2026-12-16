/**
 * @title Seed — dashboard fixtures
 * @notice Fills every surface the admin dashboard renders with varied sample
 * @notice rows: marketplace users, sellers, products, KTM verifications, fraud
 * @notice reports, support tickets (+threads), the AI model registry and the
 * @notice AI tool-invocation benchmark.
 * @dev Idempotent: every row upserts on a stable key (email, userId, reportNo,
 * @dev ticketNo, modelId, or an explicit `seed-*` id), so re-running refreshes
 * @dev the fixtures instead of duplicating them.
 * @dev Timestamps are staggered relative to `now` (and refreshed on re-run), so
 * @dev the queues look alive and the "Open Today / Closed Today" tiles on
 * @dev /contact-support show non-zero numbers.
 * @dev Cross-story fixtures, so the moderation history looks like a real tail:
 * @dev  • the ARCHIVED product is the target of the RESOLVED `DELETE_PRODUCT`
 * @dev    report, and the RESOLVED `BAN_USER` report belongs to the frozen
 * @dev    seller whose verification is `isActive: false`.
 * @dev  • PENDING reports/verifications are the freshest rows, IN_REVIEW /
 * @dev    RESOLVED / REJECTED ones are progressively older.
 * @dev Marketplace passwords are SHA-256 markers, NOT credentials (mirrors
 * @dev `lib/db/schema/seed.js`): those rows are deliberately not login-able.
 * @dev The only login-able account is the dashboard operator from `accounts.js`.
 */
const crypto = require('node:crypto');
const { installPhotos, photoUrl } = require('./catalog');
const { ktmUrl, localEvidence } = require('./demo-docs');

/**
 * @notice Marker password for marketplace fixtures.
 * @dev `bcrypt.compare` can never match a SHA-256 hex string, so these accounts
 * @dev cannot sign in — exactly the property we want for demo bodies.
 * @param {string} label Unique per fixture.
 * @returns {string} Hex marker.
 */
const markerHash = (label) => crypto.createHash('sha256').update(`seed-demo:${label}`).digest('hex');

/**
 * @notice Timestamp `days`/`hours`/`minutes` before now.
 * @param {{ days?: number, hours?: number, minutes?: number }} offset Age of the row.
 * @returns {Date} Relative date used to stagger the fixtures.
 */
const ago = ({ days = 0, hours = 0, minutes = 0 } = {}) =>
  new Date(Date.now() - ((days * 24 + hours) * 60 + minutes) * 60 * 1000);

/** @notice Marketplace accounts. Roles/sellers/src are chosen for variety. */
/** @dev Old seed email, new email, new username. */
const RENAMED_USERS = [
  ['alisa.kujou@kosply.test', 'aulia.kusuma@kosply.test', 'auliakusuma'],
  ['manhattan.cafe@kosply.test', 'maya.kartika@kosply.test', 'mayakartika'],
  ['arima.kousei@kosply.test', 'arif.kurniawan@kosply.test', 'arifkurniawan'],
];

const USERS = [
  { email: 'arif.kurniawan@kosply.test', username: 'arifkurniawan', name: 'Muhammad Arif Kurniawan', universitas: 'Universitas Brawijaya', programStudi: 'Teknik Mesin', role: 'BUYER' },
  { email: 'aulia.kusuma@kosply.test', username: 'auliakusuma', name: 'Aulia Kusumawardani', universitas: 'Universitas Brawijaya', programStudi: 'Teknologi Informasi', role: 'SELLER', bio: 'Lapak mahasiswa TI: laptop, buku, dan alat praktikum bekas.' },
  { email: 'maya.kartika@kosply.test', username: 'mayakartika', name: 'Maya Kartika Sari', universitas: 'Universitas Negeri Malang', programStudi: 'Pendidikan Tata Boga', role: 'SELLER', bio: 'Peralatan kos & dapur, semua masih layak pakai.' },
  { email: 'bima.aryo@kosply.test', username: 'bimaaryo', name: 'Bima Aryo', universitas: 'Universitas Muhammadiyah Malang', programStudi: 'Farmasi', role: 'SELLER', bio: 'Jual barang elektronik bekas.', isActive: false },
  { email: 'nadia.putri@kosply.test', username: 'nadiaputri', name: 'Nadia Putri', universitas: 'Universitas Brawijaya', programStudi: 'Ilmu Komputer', role: 'BUYER' },
  { email: 'raka.pratama@kosply.test', username: 'rakapratama', name: 'Raka Pratama', universitas: 'Politeknik Negeri Malang', programStudi: 'Teknik Elektro', role: 'BUYER' },
  { email: 'dimas.saputra@kosply.test', username: 'dimassaputra', name: 'Dimas Saputra', universitas: 'Universitas Muhammadiyah Malang', programStudi: 'Akuntansi', role: 'BUYER' },
  { email: 'clara.wijaya@kosply.test', username: 'clarawijaya', name: 'Clara Wijaya', universitas: 'Universitas Ma Chung', programStudi: 'Desain Komunikasi Visual', role: 'BUYER' },
  { email: 'intan.permata@kosply.test', username: 'intanpermata', name: 'Intan Permata', universitas: 'Universitas Negeri Malang', programStudi: 'Pendidikan Bahasa Inggris', role: 'BUYER' },
  { email: 'sinta.dewi@kosply.test', username: 'sintadewi', name: 'Sinta Dewi', universitas: 'Universitas Brawijaya', programStudi: 'Agroteknologi', role: 'BUYER' },
  { email: 'yusuf.maulana@kosply.test', username: 'yusufmaulana', name: 'Yusuf Maulana', universitas: 'Institut Teknologi Nasional Malang', programStudi: 'Teknik Sipil', role: 'BUYER' },
];

/** @notice Catalog rows. Statuses cover ACTIVE / SOLD / ARCHIVED. */
const PRODUCTS = [
  { id: 'seed-product-1', sellerEmail: 'aulia.kusuma@kosply.test', title: 'Laptop ThinkPad X230', description: 'ThinkPad X230 dengan i5 generasi 3, RAM 8GB, dan SSD 256GB, jadi booting cepat. Baterai masih tahan sekitar 3 jam untuk mengetik. Ada lecet pemakaian di bodi, layar dan keyboard normal. Sudah terpasang Windows dan Office. Bisa tes di tempat sebelum bayar.', price: 2650000, stock: 1, category: 'Elektronik', latitude: -7.95231, longitude: 112.61502, locationLabel: 'Kos daerah UB, Ketawanggede, Malang', imageUrls: [photoUrl('laptop-thinkpad-t440')] },
  { id: 'seed-product-2', sellerEmail: 'aulia.kusuma@kosply.test', title: 'Buku Kalkulus Purcell Edisi 9', description: 'Buku Kalkulus Purcell edisi 9, wajib untuk Kalkulus 1 dan 2 di banyak jurusan teknik dan MIPA. Ada coretan tipis di bab 1 sampai 2, sisanya masih bersih. Semua halaman lengkap dan jilid kuat. Cocok untuk mahasiswa baru yang mau hemat.', price: 45000, stock: 2, category: 'Buku', latitude: -7.96012, longitude: 112.61755, locationLabel: 'Perpustakaan UM, Malang', imageUrls: [photoUrl('buku-kalkulus')] },
  { id: 'seed-product-3', sellerEmail: 'maya.kartika@kosply.test', title: 'Kipas angin kos Cosmos', description: 'Kipas angin Cosmos untuk kamar kos, anginnya masih kencang dan dingin. Semua tombol kecepatan normal dan putar kiri kanan berfungsi. Minus dus karena sudah dibuang. Sudah dibersihkan sebelum dijual. Ambil sendiri di kos ya.', price: 150000, stock: 1, category: 'Peralatan Kos', latitude: -7.9217, longitude: 112.5979, locationLabel: 'Tlogomas dekat UMM, Malang', imageUrls: [photoUrl('kipas-angin-meja')] },
  { id: 'seed-product-4', sellerEmail: 'maya.kartika@kosply.test', title: 'Rice cooker mini Miyako', description: 'Rice cooker mini Miyako kapasitas 1,2 liter, semua fungsi masak dan penghangat normal. Lapisan anti lengket masih bagus. Bonus mangkuk kukus untuk telur atau sayur. Cocok untuk anak kos yang sering masak sendiri.', price: 95000, stock: 1, category: 'Peralatan Kos', latitude: -7.9465, longitude: 112.6159, locationLabel: 'Jl. Soekarno-Hatta dekat Polinema, Malang', imageUrls: [photoUrl('rice-cooker-mini')] },
  { id: 'seed-product-5', sellerEmail: 'bima.aryo@kosply.test', title: 'Sepeda lipat Element', description: 'Sepeda lipat Element, kondisi sekitar 90 persen. Ban belakang baru diganti, rem pakem, dan engsel lipat kokoh. Praktis untuk ke kampus lalu dilipat masuk kamar kos. Sudah laku bulan ini, terima kasih.', price: 1250000, stock: 0, category: 'Olahraga', latitude: -7.9412, longitude: 112.6084, locationLabel: 'Dinoyo dekat UIN Maliki, Malang', status: 'SOLD', soldAt: ago({ days: 5 }), imageUrls: [photoUrl('sepeda-lipat')] },
  { id: 'seed-product-6', sellerEmail: 'bima.aryo@kosply.test', title: 'iPhone XR 64GB ex-iCloud', description: 'iPhone XR 64GB, barang original dan bodi mulus. Face ID dan kamera normal, baterai masih sehat. Sudah logout iCloud dan siap dipakai akun baru. Dapat garansi pribadi 7 hari untuk kerusakan mesin. Bisa cek kelengkapan saat COD.', price: 3800000, stock: 1, category: 'Elektronik', latitude: -7.9558, longitude: 112.6183, locationLabel: 'Jl. Veteran depan Matos, Malang', status: 'ARCHIVED', imageUrls: [photoUrl('iphone-xr')] },
  { id: 'seed-product-7', sellerEmail: 'aulia.kusuma@kosply.test', title: 'Jas lab kimia ukuran M', description: 'Jas lab ukuran M, dipakai satu semester untuk praktikum kimia. Tidak ada noda atau bekas zat, warna putih masih rapi. Kancing lengkap dan sudah dicuci bersih. Cocok untuk mahasiswa baru MIPA atau farmasi.', price: 60000, stock: 3, category: 'Peralatan Kos', latitude: -7.9527, longitude: 112.6139, locationLabel: 'Fakultas MIPA UB, Malang', imageUrls: [photoUrl('jas-lab')] },
];

/**
 * @notice KTM applications in every review state.
 * @dev `updatedAt` ordering drives the admin queue (resubmissions jump to the
 * @dev top), so the PENDING rows are the newest.
 */
const VERIFICATIONS = [
  { userEmail: 'aulia.kusuma@kosply.test', namaLengkap: 'Aulia Kusumawardani', nim: '162112133001', universitas: 'Universitas Brawijaya', programStudi: 'Teknologi Informasi', ktmImageUrl: 'https://cdn.kosply.test/seed/ktm-alisa.jpg', status: 'APPROVED', isActive: true, action: 'APPROVE', actionNote: 'KTM valid, NIM terdaftar.', reviewedAt: ago({ days: 21 }), updatedAt: ago({ days: 21 }) },
  { userEmail: 'maya.kartika@kosply.test', namaLengkap: 'Maya Kartika Sari', nim: '204112200452', universitas: 'Universitas Negeri Malang', programStudi: 'Pendidikan Tata Boga', ktmImageUrl: 'https://cdn.kosply.test/seed/ktm-manhattan.jpg', status: 'APPROVED', isActive: true, action: 'APPROVE', actionNote: 'Data cocok dengan SIAK.', reviewedAt: ago({ days: 14 }), updatedAt: ago({ days: 14 }) },
  { userEmail: 'bima.aryo@kosply.test', namaLengkap: 'Bima Aryo', nim: '264110180033', universitas: 'Universitas Muhammadiyah Malang', programStudi: 'Farmasi', ktmImageUrl: 'https://cdn.kosply.test/seed/ktm-bima.jpg', status: 'APPROVED', isActive: false, action: 'APPROVE', actionNote: 'Disetujui; dibekukan setelah laporan penipuan RPT-SEED-008.', reviewedAt: ago({ days: 25 }), updatedAt: ago({ days: 2 }) },
  { userEmail: 'raka.pratama@kosply.test', namaLengkap: 'Raka Pratama', nim: '2131130045', universitas: 'Politeknik Negeri Malang', programStudi: 'Teknik Elektro', ktmImageUrl: 'https://cdn.kosply.test/seed/ktm-raka.jpg', status: 'PENDING', action: 'NONE', updatedAt: ago({ hours: 3 }) },
  { userEmail: 'intan.permata@kosply.test', namaLengkap: 'Intan Permata', nim: '230411600121', universitas: 'Universitas Negeri Malang', programStudi: 'Pendidikan Bahasa Inggris', ktmImageUrl: 'https://cdn.kosply.test/seed/ktm-intan.jpg', status: 'PENDING', action: 'NONE', updatedAt: ago({ hours: 9 }) },
  { userEmail: 'dimas.saputra@kosply.test', namaLengkap: 'Dimas Saputra', nim: '202210170311044', universitas: 'Universitas Muhammadiyah Malang', programStudi: 'Akuntansi', ktmImageUrl: 'https://cdn.kosply.test/seed/ktm-dimas.jpg', status: 'PENDING', action: 'NONE', updatedAt: ago({ days: 1, hours: 6 }) },
  { userEmail: 'clara.wijaya@kosply.test', namaLengkap: 'Clara Wijaya', nim: '2241023009', universitas: 'Universitas Ma Chung', programStudi: 'Desain Komunikasi Visual', ktmImageUrl: 'https://cdn.kosply.test/seed/ktm-clara.jpg', status: 'REJECTED', isActive: false, action: 'REJECT', rejectionReason: 'Foto KTM tidak terbaca (blur) — silakan unggah ulang.', actionNote: 'Menunggu unggah ulang.', reviewedAt: ago({ days: 3 }), updatedAt: ago({ days: 3 }) },
];

/**
 * @notice Fraud reports across all four states.
 * @dev `reportNo` is the idempotency key. PENDING rows are the newest so the
 * @dev dashboard escalation queue leads with fresh cases.
 */
const REPORTS = [
  { reportNo: 'RPT-SEED-001', reporterEmail: 'aulia.kusuma@kosply.test', reportedUserEmail: 'raka.pratama@kosply.test', category: 'PENIPUAN', description: 'Saat COD menunjukkan bukti transfer palsu dan minta laptop diserahkan dulu, saldo tidak pernah masuk.', evidenceUrls: ['https://cdn.kosply.test/seed/bukti-001-transfer.jpg', 'https://cdn.kosply.test/seed/bukti-001-chat.jpg'], status: 'PENDING', createdAt: ago({ hours: 4 }), updatedAt: ago({ hours: 4 }) },
  { reportNo: 'RPT-SEED-002', reporterEmail: 'nadia.putri@kosply.test', reportedProductId: 'seed-product-3', category: 'BARANG_TIDAK_SESUAI', description: 'Saat COD kipasnya lecet parah dan baling-baling goyang, tidak seperti di foto listing.', evidenceUrls: ['https://cdn.kosply.test/seed/bukti-002-foto.jpg'], status: 'PENDING', createdAt: ago({ hours: 7 }), updatedAt: ago({ hours: 7 }) },
  { reportNo: 'RPT-SEED-003', reporterEmail: 'yusuf.maulana@kosply.test', reportedProductId: 'seed-product-1', category: 'HARGA_MENYESATKAN', description: 'Harga di deskripsi 2.6jt tapi saat chat diminta tambahan 400rb "biaya pengecekan".', evidenceUrls: [], status: 'PENDING', createdAt: ago({ days: 1, hours: 2 }), updatedAt: ago({ days: 1, hours: 2 }) },
  { reportNo: 'RPT-SEED-004', reporterEmail: 'arif.kurniawan@kosply.test', reportedUserEmail: 'maya.kartika@kosply.test', category: 'SPAM', description: 'Flooding chat: produk yang sama di-bump puluhan kali dengan template identik.', evidenceUrls: ['https://cdn.kosply.test/seed/bukti-004-screenshot.png'], status: 'PENDING', createdAt: ago({ days: 2 }), updatedAt: ago({ days: 2 }) },
  { reportNo: 'RPT-SEED-005', reporterEmail: 'sinta.dewi@kosply.test', reportedProductId: 'seed-product-7', category: 'KONTEN_TIDAK_PANTAS', description: 'Foto produk memuat tulisan kasar yang tidak pantas.', evidenceUrls: [], status: 'IN_REVIEW', createdAt: ago({ days: 4 }), updatedAt: ago({ days: 1 }) },
  { reportNo: 'RPT-SEED-006', reporterEmail: 'aulia.kusuma@kosply.test', reportedUserEmail: 'dimas.saputra@kosply.test', category: 'PENIPUAN', description: 'Mengaku mahasiswa tapi NIM dan kampusnya tidak ditemukan saat dicek.', evidenceUrls: ['https://cdn.kosply.test/seed/bukti-006-nim.png'], status: 'IN_REVIEW', createdAt: ago({ days: 6 }), updatedAt: ago({ days: 2 }) },
  { reportNo: 'RPT-SEED-007', reporterEmail: 'nadia.putri@kosply.test', reportedProductId: 'seed-product-6', category: 'BARANG_PALSU', description: 'iPhone yang dijual ternyata unit refurbish pasar, bukan ex-iCloud mulus seperti klaim.', evidenceUrls: ['https://cdn.kosply.test/seed/bukti-007-imei.jpg'], status: 'RESOLVED', action: 'DELETE_PRODUCT', actionNote: 'Terbukti refurbish tidak sesuai deskripsi — listing diarsipkan.', reviewedAt: ago({ days: 5 }), createdAt: ago({ days: 10 }), updatedAt: ago({ days: 5 }) },
  { reportNo: 'RPT-SEED-008', reporterEmail: 'yusuf.maulana@kosply.test', reportedUserEmail: 'bima.aryo@kosply.test', category: 'PENIPUAN', description: 'Setelah pembayaran DP sepeda lipat, penjual menghilang dan memblokir korban.', evidenceUrls: ['https://cdn.kosply.test/seed/bukti-008-chat.jpg', 'https://cdn.kosply.test/seed/bukti-008-transfer.jpg'], status: 'RESOLVED', action: 'BAN_USER', actionNote: 'Pola penipuan DP berulang — akun dibekukan dan lapak dinonaktifkan.', reviewedAt: ago({ days: 2 }), createdAt: ago({ days: 8 }), updatedAt: ago({ days: 2 }) },
  { reportNo: 'RPT-SEED-009', reporterEmail: 'maya.kartika@kosply.test', reportedUserEmail: 'yusuf.maulana@kosply.test', category: 'LAINNYA', description: 'Pembeli terus minta nomor pribadi lewat chat walau sudah ditolak.', evidenceUrls: [], status: 'RESOLVED', action: 'WARNING', actionNote: 'Peringatan pertama, tidak ada pelanggaran lanjutan.', reviewedAt: ago({ days: 6 }), createdAt: ago({ days: 12 }), updatedAt: ago({ days: 6 }) },
  { reportNo: 'RPT-SEED-010', reporterEmail: 'arif.kurniawan@kosply.test', reportedProductId: 'seed-product-4', category: 'SPAM', description: 'Dikira spam karena diposting ulang, ternyata memang stok baru.', evidenceUrls: [], status: 'REJECTED', action: 'NONE', actionNote: 'Tidak terbukti — penjual menambah stok, bukan duplikasi.', reviewedAt: ago({ days: 9 }), createdAt: ago({ days: 13 }), updatedAt: ago({ days: 9 }) },
];

/**
 * @notice Support tickets with their thread.
 * @dev `sender: 'user'` replies as the reporter; `'admin'` replies as the seeded
 * @dev operator (`senderId` = users row); `'dashboard'` mimics a reply sent from
 * @dev the dashboard session, which has NO `users` row — exactly the null
 * @dev `senderId` + `senderName` shape `support.service.reply` writes.
 */
const TICKETS = [
  {
    ticketNo: 'KSP-SEED-001', userEmail: 'arif.kurniawan@kosply.test', category: 'AKUN', status: 'ACTIVE',
    subject: 'Tidak bisa login setelah ganti HP', description: 'Sejak ganti HP, login selalu gagal walau password benar. Sudah coba reset password.',
    createdAt: ago({ hours: 5 }), updatedAt: ago({ hours: 2 }), lastMessageAt: ago({ hours: 2 }),
    messages: [
      { id: 'seed-ksp001-m1', sender: 'user', text: 'Halo, saya tidak bisa login sejak ganti HP. Password benar tapi selalu ditolak.', createdAt: ago({ hours: 5 }) },
      { id: 'seed-ksp001-m2', sender: 'admin', text: 'Halo Arif, coba login sekali lagi ya — sesi lama di HP lama sudah kami putus. Kalau masih gagal, kirim screenshot pesan error-nya.', createdAt: ago({ hours: 3 }), isRead: true },
      { id: 'seed-ksp001-m3', sender: 'dashboard', text: 'Catatan: akun aktif, tidak ada percobaan login gagal >5x dari IP berbeda.', createdAt: ago({ hours: 2 }), isInternal: true },
    ],
  },
  {
    ticketNo: 'KSP-SEED-002', userEmail: 'nadia.putri@kosply.test', category: 'LAPORAN', status: 'ACTIVE',
    subject: 'Laporan RPT-SEED-002 belum ditinjau', description: 'Tadi pagi saya melaporkan listing kipas yang tidak sesuai foto, statusnya masih menunggu.',
    createdAt: ago({ hours: 8 }), updatedAt: ago({ hours: 4 }), lastMessageAt: ago({ hours: 4 }),
    messages: [
      { id: 'seed-ksp002-m1', sender: 'user', text: 'Laporan saya soal kipas (RPT-SEED-002) masih menunggu. Kira-kira kapan ditinjau?', createdAt: ago({ hours: 8 }) },
      { id: 'seed-ksp002-m2', sender: 'admin', text: 'Laporanmu sudah masuk antrean moderasi dan biasanya ditinjau dalam 1x24 jam. Kalau ada foto tambahan, kirim di sini ya.', createdAt: ago({ hours: 4 }), isRead: true },
    ],
  },
  {
    ticketNo: 'KSP-SEED-003', userEmail: 'clara.wijaya@kosply.test', category: 'VERIFIKASI', status: 'ACTIVE',
    subject: 'KTM saya ditolak padahal jelas', description: 'Pengajuan verifikasi ditolak dengan alasan foto blur, padahal foto saya tajam.',
    createdAt: ago({ days: 1, hours: 3 }), updatedAt: ago({ hours: 6 }), lastMessageAt: ago({ hours: 6 }),
    messages: [
      { id: 'seed-ksp003-m1', sender: 'user', text: 'Kenapa ditolak? Foto KTM saya kemarin jelas banget.', createdAt: ago({ days: 1, hours: 3 }) },
      { id: 'seed-ksp003-m2', sender: 'admin', text: 'Maaf atas ketidaknyamanannya. Coba unggah ulang dengan pencahayaan lebih terang ya, lalu ajukan lagi.', createdAt: ago({ hours: 10 }), isRead: true },
      { id: 'seed-ksp003-m3', sender: 'user', text: 'Oke, nanti saya unggah ulang.', createdAt: ago({ hours: 6 }), isRead: true },
    ],
  },
  {
    ticketNo: 'KSP-SEED-004', userEmail: 'yusuf.maulana@kosply.test', category: 'CHAT', status: 'ACTIVE',
    subject: 'Chat ke penjual tidak terkirim', description: 'Pesan chat stuck di status "mengirim" sejak tadi pagi.',
    createdAt: ago({ hours: 2 }), updatedAt: ago({ hours: 1 }), lastMessageAt: ago({ hours: 1 }),
    messages: [
      { id: 'seed-ksp004-m1', sender: 'user', text: 'Ada gangguan chat ya? Pesan saya tidak terkirim ke penjual dari pagi.', createdAt: ago({ hours: 2 }) },
      { id: 'seed-ksp004-m2', sender: 'dashboard', text: 'Dicek: antrean pesan normal, kemungkinan koneksi klien. Minta coba kirim ulang setelah buka aplikasi.', createdAt: ago({ hours: 1 }), isInternal: true },
    ],
  },
  {
    ticketNo: 'KSP-SEED-005', userEmail: 'sinta.dewi@kosply.test', category: 'PRODUK', status: 'CLOSED',
    subject: 'Produk terjual masih ada di favorit', description: 'Beberapa produk di Favorit saya sudah terjual tapi masih muncul.',
    createdAt: ago({ days: 7 }), updatedAt: ago({ hours: 20 }), lastMessageAt: ago({ hours: 21 }),
    messages: [
      { id: 'seed-ksp005-m1', sender: 'user', text: 'Produk yang sudah terjual masih ada di Favorit saya. Bisa dihapus?', createdAt: ago({ days: 7 }) },
      { id: 'seed-ksp005-m2', sender: 'admin', text: 'Bisa, buka Favorit lalu tekan ikon hati di produk itu. Produk yang sudah terjual memang tetap tampil supaya kamu tahu statusnya.', createdAt: ago({ days: 6 }), isRead: true },
      { id: 'seed-ksp005-m3', sender: 'user', text: 'Sudah saya hapus, terima kasih!', createdAt: ago({ hours: 21 }), isRead: true },
      { id: 'seed-ksp005-m4', sender: 'admin', text: 'Siap, tiket kami tutup ya. Kalau ada kendala lain silakan buka tiket baru.', createdAt: ago({ hours: 20 }), isRead: true },
    ],
  },
  {
    ticketNo: 'KSP-SEED-006', userEmail: 'arif.kurniawan@kosply.test', category: 'AKUN', status: 'CLOSED',
    subject: 'Lupa password', description: 'Kode reset password tidak pernah masuk ke email saya.',
    createdAt: ago({ days: 9 }), updatedAt: ago({ days: 8, hours: 22 }), lastMessageAt: ago({ days: 8, hours: 22 }),
    messages: [
      { id: 'seed-ksp006-m1', sender: 'user', text: 'OTP reset password tidak masuk ke email saya.', createdAt: ago({ days: 9 }) },
      { id: 'seed-ksp006-m2', sender: 'admin', text: 'Cek folder spam, lalu minta ulang kode. Jika tetap kosong hubungi kami lagi.', createdAt: ago({ days: 8, hours: 23 }), isRead: true },
      { id: 'seed-ksp006-m3', sender: 'user', text: 'Ternyata masuk folder spam. Sudah bisa. Terima kasih.', createdAt: ago({ days: 8, hours: 22 }), isRead: true },
    ],
  },
  {
    ticketNo: 'KSP-SEED-007', userEmail: 'raka.pratama@kosply.test', category: 'VERIFIKASI', status: 'CLOSED',
    subject: 'Cara upload KTM yang benar?', description: 'Bingung apakah foto KTM perlu dilihat bersama KIR kartu?',
    createdAt: ago({ days: 11 }), updatedAt: ago({ days: 10, hours: 20 }), lastMessageAt: ago({ days: 10, hours: 20 }),
    messages: [
      { id: 'seed-ksp007-m1', sender: 'user', text: 'Foto KTM perlu sambil pegang KIR kah?', createdAt: ago({ days: 11 }) },
      { id: 'seed-ksp007-m2', sender: 'admin', text: 'Tidak perlu. Cukup foto KTM asli, pencahayaan terang, seluruh kartu terlihat jelas.', createdAt: ago({ days: 10, hours: 21 }), isRead: true },
      { id: 'seed-ksp007-m3', sender: 'user', text: 'Baik, nanti saya upload ulang.', createdAt: ago({ days: 10, hours: 20 }), isRead: true },
    ],
  },
  {
    ticketNo: 'KSP-SEED-008', userEmail: 'maya.kartika@kosply.test', category: 'LAINNYA', status: 'CLOSED',
    subject: 'Saran: filter pencarian berdasarkan lokasi kampus', description: 'Sulit cari barang di kampus sendiri, pengin filter radius.',
    createdAt: ago({ days: 14 }), updatedAt: ago({ days: 13 }), lastMessageAt: ago({ days: 13 }),
    messages: [
      { id: 'seed-ksp008-m1', sender: 'user', text: 'Bisa ditambah filter "sekitar kampus saya"?', createdAt: ago({ days: 14 }) },
      { id: 'seed-ksp008-m2', sender: 'admin', text: 'Saran bagus! Sudah kami catat untuk roadmap. Terima kasih!', createdAt: ago({ days: 13, hours: 12 }), isRead: true },
    ],
  },
];

/** @notice AI model registry — pricing spread + one disabled row. */
const MODELS = [
  { modelId: 'muse-spark-1.3', name: 'Muse Spark 1.3', inputPrice: 0.15, outputPrice: 0.15, cacheReadPrice: 0.016, isActive: true },
  { modelId: 'glm-5.3-flashx', name: 'GLM-5.3 FlashX', inputPrice: 0.15, outputPrice: 0.47, cacheReadPrice: 0.016, isActive: true },
  { modelId: 'deepseek-v4.1-flash', name: 'DeepSeek V4.1 Flash', inputPrice: 0.15, outputPrice: 0.15, cacheReadPrice: 0.15, isActive: true },
  { modelId: 'gemini-3.8-flash', name: 'Gemini 3.8 Flash', inputPrice: 0.15, outputPrice: 0.15, cacheReadPrice: 0.15, isActive: true },
  { modelId: 'qwen-3.5-max', name: 'Qwen 3.5 Max', inputPrice: 1.2, outputPrice: 4.8, cacheReadPrice: 0.3, isActive: true },
  { modelId: 'llama-4-scout', name: 'Llama 4 Scout', inputPrice: 0.1, outputPrice: 0.25, cacheReadPrice: 0, isActive: false },
];

/**
 * @notice Tool-invocation mix for the benchmark surface.
 * @dev Counts are deliberately unequal (a real ranking), `failEvery` sprinkles
 * @dev failures/TIMEOUTs through each tool, and `latency` is a [min, max] band
 * @dev the generator walks deterministically.
 */
const TOOL_PLAN = [
  { tool: 'search_catalog', count: 46, failEvery: 15, latency: [220, 640] },
  { tool: 'get_product_detail', count: 27, failEvery: 0, latency: [120, 300] },
  { tool: 'go_to_screen', count: 16, failEvery: 0, latency: [40, 120] },
  { tool: 'fill_product_form', count: 12, failEvery: 12, latency: [900, 2400] },
  { tool: 'request_seller_contact', count: 10, failEvery: 5, latency: [300, 700] },
  { tool: 'send_chat_message', count: 9, failEvery: 9, latency: [300, 640] },
];

/**
 * @notice Timestamp for the n-th generated invocation.
 * @dev Day offsets stay >= 1 so no fixture lands in the future, and the hour
 * @dev cycle is weighted towards 19:00-22:00 WIB — the same peak the dashboard
 * @dev card advertises — by converting the intended local hour back to UTC.
 * @param {number} index Zero-based invocation index.
 * @returns {Date} Deterministic creation time inside the last 28 days.
 */
const invocationTime = (index) => {
  /** @dev Local (WIB) hour cycle: evening hours repeat, office hours fill in. */
  const localHours = [19, 20, 21, 22, 19, 20, 21, 13, 10, 15, 20, 21];
  const date = new Date();
  date.setUTCDate(date.getUTCDate() - (1 + (index % 28)));
  date.setUTCHours((localHours[index % localHours.length] - 7 + 24) % 24, (index * 7) % 60, 0, 0);
  return date;
};

/**
 * @notice Build the raw tool-invocation rows (no DB access).
 * @dev Regenerated from the plan on every run and inserted as a set, so the
 * @dev table always matches the plan exactly instead of accumulating stale rows.
 * @param {Record<string, string>} userIds email → user id map from the user pass.
 * @returns {object[]} Rows to insert into `tool_invocations`.
 */
const buildToolInvocations = (userIds) => {
  const callerIds = Object.values(userIds);
  const modelIds = MODELS.map((model) => model.modelId);
  const rows = [];
  let index = 0;

  for (const plan of TOOL_PLAN) {
    for (let i = 0; i < plan.count; i += 1) {
      const isFailure = plan.failEvery > 0 && i > 0 && i % plan.failEvery === 0;
      rows.push({
        id: `seed-tool-${String(index + 1).padStart(4, '0')}`,
        tool: plan.tool,
        model: modelIds[index % modelIds.length],
        userId: index % 5 === 0 ? null : callerIds[index % callerIds.length],
        status: isFailure ? (i % (plan.failEvery * 2) === 0 ? 'FAILED' : 'TIMEOUT') : 'SUCCESS',
        latencyMs: plan.latency[0] + ((index * 37) % (plan.latency[1] - plan.latency[0])),
        createdAt: invocationTime(index),
      });
      index += 1;
    }
  }

  return rows;
};

/**
 * @notice Write every dashboard fixture.
 * @param {object} db Data layer.
 * @param {{ adminUserId: string }} context Ids from `accounts.js` used for audit fields.
 * @returns {Promise<Record<string, number>>} Row counts per surface, for the run report.
 */
const seedDashboard = async (db, context) => {
  /** @type {Record<string, string>} email → user id */
  const userIds = {};
  // Older seeds used character names; move those rows so ids, products and
  // reports stay attached instead of a second account appearing.
  for (const [oldEmail, email, username] of RENAMED_USERS) {
    const old = await db.selectOne('users', { where: { email: oldEmail }, columns: ['id'] });
    const taken = await db.selectOne('users', { where: { email }, columns: ['id'] });
    if (old && !taken) await db.updateMany('users', { email, username }, { where: { id: old.id } });
  }

  for (const user of USERS) {
    const record = await db.upsert('users', {
        email: user.email,
        username: user.username,
        name: user.name,
        passwordHash: markerHash(user.email),
        universitas: user.universitas,
        programStudi: user.programStudi,
        role: user.role,
        bio: user.bio ?? null,
        isActive: user.isActive ?? true,
      }, { where: { email: user.email }, update: { name: user.name, universitas: user.universitas, programStudi: user.programStudi, role: user.role, isActive: user.isActive ?? true, bio: user.bio ?? null } });
    userIds[user.email] = record.id;
  }

  // Real photos for these listings, copied into /uploads as seed-<slug>.jpg.
  installPhotos(['laptop-thinkpad-t440', 'buku-kalkulus', 'kipas-angin-meja', 'rice-cooker-mini', 'sepeda-lipat', 'iphone-xr', 'jas-lab']);
  for (const product of PRODUCTS) {
    const { id, sellerEmail, ...fields } = product;
    const data = { ...fields, sellerId: userIds[sellerEmail] };
    await db.upsert('products', { id, ...data }, { where: { id }, update: data });
  }

  for (const verification of VERIFICATIONS) {
    const { userEmail, reviewedAt, updatedAt, ...fields } = verification;
    const userId = userIds[userEmail];
    const data = {
      ...fields,
      ktmImageUrl: ktmUrl(userEmail.split('@')[0], fields),
      userId,
      reviewedAt: reviewedAt ?? null,
      reviewedBy: reviewedAt ? context.adminUserId : null,
    };
    await db.upsert('seller_verifications', { ...data, ...(updatedAt && { updatedAt }) }, { where: { userId }, update: { ...data, updatedAt: updatedAt ?? new Date() } });
  }

  for (const report of REPORTS) {
    const { reporterEmail, reportedUserEmail, createdAt, updatedAt, ...fields } = report;
    const data = {
      ...fields,
      evidenceUrls: localEvidence(fields.evidenceUrls, fields.description),
      reporterId: userIds[reporterEmail],
      reportedUserId: reportedUserEmail ? userIds[reportedUserEmail] : null,
      reviewedBy: fields.reviewedAt ? context.adminUserId : null,
    };
    await db.upsert('reports', { ...data, createdAt, updatedAt }, { where: { reportNo: report.reportNo }, update: { ...data, createdAt, updatedAt } });
  }

  for (const ticket of TICKETS) {
    const { userEmail, messages, ...fields } = ticket;
    const userId = userIds[userEmail];
    const ticketData = { ...fields, userId };
    await db.upsert('support_tickets', ticketData, { where: { ticketNo: ticket.ticketNo }, update: ticketData });
    const ticketRow = await db.selectOne('support_tickets', { where: { ticketNo: ticket.ticketNo } });

    for (const message of messages) {
      const isUser = message.sender === 'user';
      const isDashboard = message.sender === 'dashboard';
      const messageData = {
        ticketId: ticketRow.id,
        senderId: isDashboard ? null : isUser ? userId : context.adminUserId,
        senderRole: isUser ? 'BUYER' : 'SUPER_ADMIN',
        senderName: isDashboard ? 'Ops Kosply (dashboard)' : null,
        text: message.text,
        isInternal: message.isInternal ?? false,
        isRead: message.isRead ?? false,
        createdAt: message.createdAt,
      };
      await db.upsert('support_messages', { id: message.id, ...messageData }, { where: { id: message.id }, update: messageData });
    }
  }

  for (const model of MODELS) {
    await db.upsert('ai_models', model, { where: { modelId: model.modelId }, update: model });
  }

  // Tool invocations are a log, not a mutable entity: the plan is regenerated
  // and re-inserted as a set, so the table always matches TOOL_PLAN instead of
  // accumulating stale rows from an earlier plan.
  await db.remove('tool_invocations', { where: { id: { startsWith: 'seed-tool-' } } });
  const toolInvocations = buildToolInvocations(userIds);
  // Sequential inserts rather than one multi-row statement: these carry a
  // generated primary key each, so a single statement would buy nothing and a
  // partial failure would be harder to reason about than a plain loop.
  for (const invocation of toolInvocations) {
    await db.insert('tool_invocations', invocation);
  }

  return {
    users: USERS.length,
    products: PRODUCTS.length,
    verifications: VERIFICATIONS.length,
    reports: REPORTS.length,
    tickets: TICKETS.length,
    ticketMessages: TICKETS.reduce((total, ticket) => total + ticket.messages.length, 0),
    models: MODELS.length,
    toolInvocations: toolInvocations.length,
  };
};

module.exports = { seedDashboard };
