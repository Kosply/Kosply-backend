/**
 * @title Malang catalog fixtures
 * @notice 32 second-hand student listings sold by 8 Malang students. Each
 * @notice listing is pinned near its seller's campus and shown with a real
 * @notice photo from `seed/assets/products/`.
 * @dev `query` is the Openverse search used by `scripts/seed/fetch-product-photos.js`
 * @dev to pick the photo. `slug` names both the asset file and the product id.
 */

/**
 * @dev Spots around Malang's campuses. Coordinates are approximate centres; the
 * @dev seeder adds a small deterministic offset so pins do not stack.
 */
const MALANG_SPOTS = {
  ub: { label: 'Kos daerah UB, Ketawanggede, Malang', lat: -7.9525, lng: 112.6145 },
  um: { label: 'Sumbersari dekat UM, Malang', lat: -7.96, lng: 112.617 },
  umm: { label: 'Tlogomas dekat UMM, Malang', lat: -7.9213, lng: 112.5973 },
  polinema: { label: 'Jl. Soekarno-Hatta dekat Polinema, Malang', lat: -7.9466, lng: 112.6157 },
  uin: { label: 'Dinoyo dekat UIN Maliki, Malang', lat: -7.9409, lng: 112.608 },
  klojen: { label: 'Jl. Kertanegara, Klojen, Malang', lat: -7.973, lng: 112.634 },
  sawojajar: { label: 'Sawojajar, Kedungkandang, Malang', lat: -7.969, lng: 112.658 },
  veteran: { label: 'Jl. Veteran depan Matos, Malang', lat: -7.956, lng: 112.618 },
};

/**
 * @dev Sellers: fictional students, approved and active, not loginable (marker
 * @dev password). Each lists near `spot`. NIMs follow the 8-15 digit rule.
 */
const SELLERS = [
  { email: 'rizky.ramadhan@kosply.test', username: 'rizky.ramadhan', name: 'Rizky Ramadhan', universitas: 'Universitas Brawijaya', programStudi: 'Teknik Informatika', nim: '215150200111045', spot: 'ub', bio: 'Anak TI UB. Jual gadget dan perlengkapan kuliah yang sudah jarang dipakai.' },
  { email: 'ayu.lestari@kosply.test', username: 'ayu.lestari', name: 'Ayu Lestari', universitas: 'Universitas Negeri Malang', programStudi: 'Pendidikan Biologi', nim: '2203416012', spot: 'um', bio: 'Pindahan kos, beberapa barang harus dilepas. COD sekitar UM.' },
  { email: 'fikri.hidayat@kosply.test', username: 'fikri.hidayat', name: 'Fikri Hidayat', universitas: 'Universitas Muhammadiyah Malang', programStudi: 'Teknik Mesin', nim: '202110120311', spot: 'umm', bio: 'Suka olahraga dan otak-atik sepeda. Barang dicek dulu sebelum dijual.' },
  { email: 'nabila.putri@kosply.test', username: 'nabila.putri', name: 'Nabila Putri', universitas: 'Politeknik Negeri Malang', programStudi: 'Teknik Elektronika', nim: '2141160078', spot: 'polinema', bio: 'Mahasiswi Polinema, lapak elektronik kecil-kecilan. Bisa tes di tempat.' },
  { email: 'hafiz.maulana@kosply.test', username: 'hafiz.maulana', name: 'Hafiz Maulana', universitas: 'UIN Maulana Malik Ibrahim Malang', programStudi: 'Pendidikan Bahasa Arab', nim: '210104110093', spot: 'uin', bio: 'Banyak buku dan perlengkapan kos. Harga bisa nego untuk sesama mahasiswa.' },
  { email: 'dinda.maharani@kosply.test', username: 'dinda.maharani', name: 'Dinda Maharani', universitas: 'Universitas Brawijaya', programStudi: 'Ilmu Komunikasi', nim: '205120207111022', spot: 'veteran', bio: 'Preloved fashion dan hobi. Semua barang sudah dicuci dan dicek.' },
  { email: 'yoga.pratama@kosply.test', username: 'yoga.pratama', name: 'Yoga Pratama', universitas: 'Universitas Merdeka Malang', programStudi: 'Manajemen', nim: '22012011045', spot: 'klojen', bio: 'Sebentar lagi lulus, cuci gudang barang kos. Ketemuan di kampus atau kos.' },
  { email: 'salsa.amelia@kosply.test', username: 'salsa.amelia', name: 'Salsa Amelia', universitas: 'Universitas Islam Malang', programStudi: 'Farmasi', nim: '21801101058', spot: 'sawojajar', bio: 'Jual barang rumah tangga dan kecantikan yang masih bagus.' },
];

/**
 * @dev [slug, seller username, title, category, price, description, Openverse query].
 * @dev Descriptions read like a real listing: what it is, its condition, what
 * @dev comes with it, and how the hand-over works.
 */
const PRODUCTS = [
  ['laptop-thinkpad-t440', 'rizky.ramadhan', 'Laptop MacBook Air 13 inch 2015', 'Elektronik', 4250000,
    'MacBook Air 13 inch tahun 2015, prosesor i5, RAM 8GB, SSD 128GB. Dipakai untuk kuliah dan ngoding ringan, tidak pernah servis atau bongkar. Baterai masih tahan sekitar 4 jam untuk browsing. Ada lecet halus di bodi bawah, layar mulus tanpa dead pixel. Dapat charger original dan sleeve. Bisa tes dulu di kos sebelum bayar.', 'thinkpad'],
  ['monitor-24-inch', 'nabila.putri', 'Monitor 24 inch Full HD', 'Elektronik', 1150000,
    'Monitor 24 inch resolusi 1920x1080, enak untuk desain, ngoding, dan nonton. Tidak ada dead pixel dan tidak ada garis di layar. Port HDMI dan VGA normal semua. Bonus kabel HDMI 1,5 meter dan kabel power. Dijual karena sekarang lebih sering pakai laptop saja. Bisa dicoba di tempat, bawa laptop sendiri ya.', 'computer monitor desk'],
  ['mouse-wireless', 'rizky.ramadhan', 'Mouse Wireless Logitech', 'Elektronik', 95000,
    'Mouse wireless Logitech, receiver USB masih ada. Klik kiri dan kanan empuk, scroll lancar tanpa loncat. Pakai baterai AA yang baru diganti minggu lalu. Cocok untuk yang bosan pakai touchpad saat mengerjakan tugas. Bisa COD di sekitar kampus UB.', 'wireless computer mouse'],
  ['keyboard-mechanical', 'rizky.ramadhan', 'Keyboard Mechanical Blue Switch', 'Elektronik', 275000,
    'Keyboard mechanical dengan blue switch, bunyinya clicky dan enak untuk mengetik. Semua tombol berfungsi, lampu nyala semua dengan beberapa mode. Keycaps sudah dibersihkan dan tidak mengkilap parah. Kabel USB bisa dilepas. Dijual karena pindah ke keyboard yang lebih senyap supaya tidak mengganggu teman kos.', 'mechanical keyboard'],
  ['headphone-over-ear', 'nabila.putri', 'Headphone Over-ear Bass', 'Elektronik', 180000,
    'Headphone over-ear dengan bass yang mantap, enak untuk dengar musik atau nonton film. Suara kiri dan kanan normal, tidak ada kresek. Busa telinga masih empuk dan tidak mengelupas. Kabel jack 3,5 mm, bisa dipakai di laptop maupun HP. Pemakaian sekitar satu tahun dan terawat.', 'headphones'],
  ['kalkulator-casio', 'hafiz.maulana', 'Kalkulator Scientific Casio fx-991', 'Alat Tulis', 120000,
    'Kalkulator scientific Casio fx-991 yang sudah menemani dari semester satu sampai lulus mata kuliah kalkulus dan statistika. Layar jelas dan semua tombol masih responsif. Pakai tenaga surya ditambah baterai, jadi awet. Diizinkan untuk ujian di banyak fakultas. Dapat cover pelindungnya juga.', 'scientific calculator'],
  ['rice-cooker-mini', 'ayu.lestari', 'Rice Cooker Mini 1 Liter', 'Peralatan Kos', 135000,
    'Rice cooker mini kapasitas 1 liter, pas untuk satu sampai dua orang anak kos. Fungsi masak dan penghangat normal, nasi tidak gosong. Lapisan anti lengket di panci masih bagus. Dapat sendok nasi dan gelas takar. Dijual karena mau pindah ke kos yang sudah ada dapurnya.', 'rice cooker'],
  ['kipas-angin-meja', 'ayu.lestari', 'Kipas Angin Meja 3 Kecepatan', 'Peralatan Kos', 85000,
    'Kipas angin meja dengan tiga pilihan kecepatan dan bisa berputar kiri kanan. Anginnya masih kencang dan tidak berisik, cocok untuk kamar kos yang panas di siang hari. Baling-baling dan cover sudah dibersihkan. Kabel utuh tanpa sambungan. Ambil di sekitar UM ya.', 'electric fan'],
  ['dispenser-galon', 'salsa.amelia', 'Termos Pompa Air Panas 3 Liter', 'Peralatan Kos', 120000,
    'Termos pompa stainless kapasitas 3 liter. Air panas masih hangat sampai sore, cocok untuk bikin kopi, teh, atau mi instan tanpa bolak-balik ke dapur. Pompa tekan lancar dan tidak bocor. Bagian dalam sudah dibersihkan dari kerak. Ada beberapa unit kalau mau beli sekaligus.', 'water dispenser'],
  ['lampu-belajar', 'hafiz.maulana', 'Lampu Belajar LED Lipat', 'Peralatan Kos', 65000,
    'Lampu belajar LED yang bisa dilipat, dengan tiga mode warna cahaya dari putih sampai kuning hangat. Terang redupnya diatur dengan sentuhan. Daya dari kabel USB, bisa dicolok ke laptop atau charger HP. Cahaya tidak berkedip, aman di mata untuk begadang mengerjakan tugas.', 'desk lamp'],
  ['setrika', 'salsa.amelia', 'Setrika Listrik Philips', 'Peralatan Kos', 90000,
    'Setrika listrik Philips, panasnya cepat dan stabil sesuai pengaturan suhu. Tapak setrika masih mulus tanpa gores, jadi tidak menyangkut di baju. Kabel panjang dan tanpa sambungan. Cocok untuk anak kos yang malas ke laundry. Kondisi bersih dan siap pakai.', 'clothes iron'],
  ['kasur-lipat', 'yoga.pratama', 'Kasur Lipat Busa 90x200', 'Furnitur', 300000,
    'Kasur lipat busa ukuran 90x200 cm dengan tebal 10 cm. Busa masih padat dan tidak kempes di tengah. Bisa dilipat jadi tiga untuk disimpan atau dijadikan sofa. Sarungnya bisa dilepas dan baru dicuci minggu lalu. Dijual karena kos baru sudah ada ranjang. Ambil sendiri di daerah Klojen, bisa dibantu angkat.', 'foam mattress'],
  ['meja-lipat', 'yoga.pratama', 'Meja Belajar Lipat Kayu', 'Furnitur', 110000,
    'Meja belajar lipat dari kayu, muat laptop, buku, dan lampu belajar. Kakinya kokoh dan tidak goyang saat dipakai menulis. Kalau tidak dipakai bisa dilipat dan diselipkan di balik lemari. Ada sedikit bekas gelas di permukaan, tidak mengganggu. Cocok untuk kamar kos yang sempit.', 'desk'],
  ['kursi-belajar', 'dinda.maharani', 'Kursi Belajar Putar', 'Furnitur', 275000,
    'Kursi belajar putar dengan sandaran punggung, tinggi dudukan bisa diatur. Roda masih lancar di lantai keramik. Busa dudukan masih empuk dan tidak sobek. Enak untuk duduk lama saat mengerjakan skripsi. Dijual karena mau pulang kampung. Ambil sendiri di dekat Matos.', 'office chair'],
  ['rak-buku', 'hafiz.maulana', 'Rak Buku Susun 4 Tingkat', 'Furnitur', 150000,
    'Rak buku susun empat tingkat, bisa untuk buku, baju lipat, atau perlengkapan mandi. Bongkar pasang tanpa alat, semua sambungan lengkap dan tidak ada yang hilang. Kuat menahan buku-buku tebal. Kondisi bersih. Bisa dibongkar dulu supaya gampang dibawa motor.', 'bookshelf'],
  ['buku-kalkulus', 'nabila.putri', 'Paket Buku Teks Kuliah Bekas isi 10', 'Buku', 250000,
    'Paket sepuluh buku teks kuliah bekas, campuran sains, biologi sel, dan kedokteran dasar. Cocok untuk mahasiswa semester awal atau yang butuh referensi tugas. Ada sedikit stabilo dan catatan pensil di beberapa bab, semua halaman lengkap. Lebih hemat dibanding beli satu per satu. Daftar judul bisa ditanyakan lewat chat.', 'calculus'],
  ['buku-pemrograman', 'rizky.ramadhan', 'Buku Belajar Pemrograman Python', 'Buku', 60000,
    'Buku belajar pemrograman Python dari dasar sampai pemrograman berorientasi objek, lengkap dengan contoh kode dan latihan. Kondisi seperti baru, tanpa coretan dan tanpa lipatan. Cocok untuk mahasiswa baru TI atau yang mau belajar ngoding sendiri. Bisa COD di sekitar UB.', 'python programming book'],
  ['novel-bekas', 'dinda.maharani', 'Paket Novel Bekas isi 5', 'Buku', 100000,
    'Paket lima novel bekas, kebanyakan thriller dan misteri. Sampul utuh, kertas sedikit menguning karena umur. Tidak ada halaman yang hilang. Cocok untuk bacaan santai di sela kuliah. Judul lengkap bisa ditanyakan, dan bisa juga beli satuan.', 'stack of novels'],
  ['kamus-inggris', 'hafiz.maulana', 'Kamus Inggris-Indonesia Tebal', 'Buku', 55000,
    'Kamus Inggris-Indonesia edisi tebal, lengkap dengan contoh kalimat dan cara baca. Halaman lengkap dan jilidnya masih kuat. Sangat membantu untuk persiapan TOEFL, membaca jurnal, atau tugas mata kuliah bahasa Inggris. Sudah dilapisi sampul plastik.', 'english dictionary book'],
  ['jaket-almamater', 'dinda.maharani', 'Jaket Hoodie Polos Merah', 'Pakaian', 90000,
    'Hoodie polos warna merah ukuran L, bahan fleece tebal dan hangat untuk malam Malang yang dingin. Sudah dicuci dan disetrika, tidak ada noda atau bolong. Kantong dan tali hoodie masih lengkap. Baru dipakai beberapa kali karena kebesaran.', 'hoodie'],
  ['sepatu-sneakers', 'fikri.hidayat', 'Sepatu Sneakers Size 42', 'Pakaian', 220000,
    'Sepatu sneakers ukuran 42, nyaman untuk kuliah sehari-hari atau jalan santai. Baru dipakai beberapa kali, sol masih tebal dan tidak licin. Bagian dalam bersih, tidak bau, dan sudah dicuci. Tali sepatu masih bagus. Dijual karena ukurannya ternyata kurang pas di kaki.', 'sneakers'],
  ['tas-ransel', 'nabila.putri', 'Tas Ransel Laptop 15 inch', 'Pakaian', 140000,
    'Tas ransel dengan kompartemen laptop berbusa sampai 15 inch. Banyak kantong untuk charger, botol minum, dan alat tulis. Semua resleting lancar, tali bahu empuk dan bisa diatur. Bahannya tahan cipratan air, cocok untuk musim hujan. Kondisi masih kokoh.', 'backpack'],
  ['kemeja-flanel', 'dinda.maharani', 'Kemeja Flanel Kotak-kotak', 'Pakaian', 65000,
    'Kemeja flanel motif kotak-kotak merah hitam ukuran M. Bahannya tebal tapi tetap adem, bisa juga dipakai sebagai luaran. Warna tidak pudar dan tidak ada benang lepas. Sudah dicuci bersih dan wangi. Cocok untuk kuliah atau nongkrong sore.', 'flannel'],
  ['raket-badminton', 'fikri.hidayat', 'Raket Badminton Yonex', 'Olahraga', 260000,
    'Raket badminton Yonex, frame tidak retak dan tidak bengkok. Senar baru diganti bulan lalu dengan tension sedang, grip juga baru. Enak untuk main rutin di GOR kampus. Dapat tas raket. Bisa dicoba pukul dulu kalau ketemu di sekitar UMM.', 'badminton racket'],
  ['bola-futsal', 'fikri.hidayat', 'Bola Futsal Size 4', 'Olahraga', 120000,
    'Bola futsal ukuran 4, standar lapangan futsal. Tidak bocor, tekanan anginnya stabil seminggu tanpa dipompa. Jahitan masih rapi, kulit luar ada sedikit lecet bekas pemakaian. Cocok untuk main bareng teman kos. Bonus jarum pompa.', 'futsal ball'],
  ['matras-yoga', 'salsa.amelia', 'Matras Yoga 6mm', 'Olahraga', 80000,
    'Matras yoga setebal 6 mm dengan permukaan anti slip, jadi tidak bergeser saat dipakai. Nyaman untuk yoga, pilates, atau sit up di kamar kos. Dapat tas jinjing dan tali pengikat. Sudah dibersihkan dengan cairan antibakteri. Dijual karena sekarang lebih sering olahraga di luar.', 'yoga mat'],
  ['sepeda-lipat', 'fikri.hidayat', 'Sepeda Lipat 20 inch', 'Olahraga', 1350000,
    'Sepeda lipat dengan roda 20 inch, praktis untuk ke kampus dan bisa dilipat masuk kamar kos. Rem depan dan belakang pakem, rantai baru diservis dan diberi pelumas. Ban baru diganti bulan lalu. Engsel lipatnya kokoh dan tidak goyang. Bisa test ride dulu di sekitar Tlogomas.', 'folding bike'],
  ['gitar-akustik', 'yoga.pratama', 'Gitar Akustik Yamaha', 'Hobi', 650000,
    'Gitar akustik Yamaha, suaranya nyaring dengan sustain bagus. Senar baru diganti dan action rendah, jadi enak untuk pemula. Leher gitar lurus dan tidak ada retak di body. Bonus softcase, capo, dan beberapa pick. Dijual karena jarang dimainkan sejak sibuk skripsi.', 'acoustic guitar'],
  ['kamera-analog', 'dinda.maharani', 'Kamera Analog Film 35mm', 'Hobi', 850000,
    'Kamera analog film 35 mm, shutter berfungsi normal di semua speed. Lensa bersih tanpa jamur atau embun. Light meter masih jalan dengan baterai baru. Sudah dites satu roll dan hasilnya bagus, contoh foto bisa dikirim lewat chat. Cocok untuk yang mau mulai hobi foto film.', 'film camera 35mm'],
  ['board-game', 'yoga.pratama', 'Board Game Catan', 'Hobi', 300000,
    'Board game Catan versi standar untuk tiga sampai empat pemain. Semua komponen lengkap, mulai dari papan, kartu sumber daya, rumah, kota, sampai dadu, dan sudah dihitung ulang. Kotaknya sedikit penyok di sudut. Seru untuk main bareng teman kos saat malam minggu.', 'catan'],
  ['skincare-set', 'salsa.amelia', 'Paket Skincare Pelembap Baru', 'Kecantikan', 95000,
    'Paket pelembap dan krim wajah, semuanya baru dengan segel masih rapat. Salah beli varian karena kulit saya berminyak, sedangkan ini untuk kulit kering. Tanggal kedaluwarsa masih lebih dari setahun. Bisa beli satuan, harga satuan tanya lewat chat.', 'moisturizer'],
  ['payung-lipat', 'ayu.lestari', 'Payung Lipat Otomatis', 'Lainnya', 45000,
    'Payung lipat dengan tombol buka tutup otomatis, praktis dibawa di tas. Rangkanya kuat dan tidak gampang terbalik kena angin. Kainnya tidak bocor, cocok untuk hujan sore di Malang. Dapat sarung payung. Kondisi masih seperti baru.', 'folding umbrella'],
].map(([slug, seller, title, category, price, description, query]) => ({
  slug,
  seller,
  title,
  category,
  price,
  description,
  query,
}));

/**
 * @dev Photos for the older dashboard fixtures in `dashboard.js` that have no
 * @dev catalog twin. Fetched like the catalog photos, but not listed here.
 */
const EXTRA_PHOTOS = [
  { slug: 'iphone-xr', query: 'iphone' },
  { slug: 'jas-lab', query: 'lab coat' },
];

/**
 * @dev Every seller that gets a profile picture: the catalog sellers plus the
 * @dev older ones from `dashboard.js` and the dev seed. Pictures are DiceBear
 * @dev "Notionists" illustrations (CC0), not photos of real people, so no real
 * @dev person's face stands in for a fictional account.
 */
const AVATAR_USERNAMES = [
  ...SELLERS.map((s) => s.username),
  'auliakusuma',
  'mayakartika',
  'bimaaryo',
  'sellerdev',
];

/**
 * @dev DiceBear seed per username when the username's own seed draws a look
 * @dev that does not suit the persona; the pairs simply swap drawings.
 */
const AVATAR_SEEDS = {
  'ayu.lestari': 'fikri.hidayat',
  'fikri.hidayat': 'ayu.lestari',
  'rizky.ramadhan': 'dinda.maharani',
  'dinda.maharani': 'rizky.ramadhan',
  'yoga.pratama': 'mayakartika',
  mayakartika: 'yoga.pratama',
};

module.exports = { MALANG_SPOTS, SELLERS, PRODUCTS, EXTRA_PHOTOS, AVATAR_USERNAMES, AVATAR_SEEDS };
