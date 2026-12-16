/**
 * @title Demo documents
 * @notice Writes the KTM scans and report evidence the seed points at, as
 * small SVG files in the upload dir, so the dashboard opens a real picture
 * instead of a dead `cdn.kosply.test` link.
 * @dev Every file is stamped "CONTOH · DATA DEMO" and shows only the
 * fictional seed person's data, so nothing here passes for a real card.
 * Generated on each seed run: no binary assets to keep in sync.
 */
const fs = require('node:fs');
const path = require('node:path');
const { uploadDir, PUBLIC_PREFIX } = require('../lib/server/services/uploads/upload.service');

const publicBase = () =>
  (process.env.PUBLIC_BASE_URL || 'http://127.0.0.1:3500').trim().replace(/\/$/, '');

const escapeXml = (text) =>
  String(text ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');

/** @dev Safe file stem: lowercase letters, digits, dots and dashes only. */
const stem = (key) => String(key).toLowerCase().replace(/[^a-z0-9.-]+/g, '-');

const write = (fileName, svg) => {
  const dir = uploadDir();
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, fileName), svg);
  return `${publicBase()}${PUBLIC_PREFIX}/${fileName}`;
};

const stamp = (width, height) =>
  `<text x="${width / 2}" y="${height / 2 + 20}" text-anchor="middle" font-size="44" font-weight="700" fill="#dc2626" fill-opacity="0.18" transform="rotate(-18 ${width / 2} ${height / 2})">CONTOH · DATA DEMO</text>`;

/**
 * @notice Writes a sample student card and returns its URL.
 * @param {string} key Username or other stable key, used in the file name.
 * @param {{ namaLengkap: string, nim: string, universitas: string, programStudi: string }} card
 * @returns {string} Public URL of `seed-ktm-<key>.svg`.
 */
const ktmUrl = (key, card) => {
  const initials = String(card.namaLengkap || '?')
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0] || '')
    .join('')
    .toUpperCase();
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400" viewBox="0 0 640 400" font-family="Arial, Helvetica, sans-serif">
  <rect width="640" height="400" rx="24" fill="#f8fafc" stroke="#cbd5e1" stroke-width="2"/>
  <rect width="640" height="86" rx="24" fill="#1e3a8a"/>
  <rect y="62" width="640" height="24" fill="#1e3a8a"/>
  <text x="32" y="40" font-size="15" fill="#bfdbfe" letter-spacing="2">KARTU TANDA MAHASISWA</text>
  <text x="32" y="68" font-size="22" font-weight="700" fill="#ffffff">${escapeXml(card.universitas)}</text>
  <rect x="32" y="116" width="150" height="190" rx="12" fill="#e2e8f0"/>
  <text x="107" y="226" text-anchor="middle" font-size="54" font-weight="700" fill="#64748b">${escapeXml(initials)}</text>
  <text x="212" y="140" font-size="13" fill="#64748b">Nama</text>
  <text x="212" y="164" font-size="22" font-weight="700" fill="#0f172a">${escapeXml(card.namaLengkap)}</text>
  <text x="212" y="204" font-size="13" fill="#64748b">NIM</text>
  <text x="212" y="228" font-size="22" font-weight="700" fill="#0f172a" letter-spacing="1">${escapeXml(card.nim)}</text>
  <text x="212" y="268" font-size="13" fill="#64748b">Program studi</text>
  <text x="212" y="292" font-size="19" fill="#0f172a">${escapeXml(card.programStudi)}</text>
  <text x="32" y="368" font-size="12" fill="#94a3b8">Gambar contoh untuk demo Kosply, bukan kartu asli.</text>
  ${stamp(640, 400)}
</svg>
`;
  return write(`seed-ktm-${stem(key)}.svg`, svg);
};

/**
 * @notice Writes a sample evidence picture and returns its URL.
 * @param {string} name File stem, e.g. `bukti-001-chat`.
 * @param {string} caption What the evidence shows, from the report text.
 * @returns {string} Public URL of `seed-<name>.svg`.
 */
const evidenceUrl = (name, caption) => {
  const words = String(caption).split(/\s+/);
  const lines = [];
  let line = '';
  for (const word of words) {
    if ((line + ' ' + word).trim().length > 34) {
      lines.push(line.trim());
      line = word;
    } else {
      line = `${line} ${word}`;
    }
  }
  if (line.trim()) lines.push(line.trim());
  const kind = /chat|screenshot/i.test(name) ? 'Tangkapan layar chat' : /transfer/i.test(name) ? 'Bukti transfer' : 'Foto bukti';
  const body = lines
    .slice(0, 6)
    .map((text, i) => `<text x="40" y="${190 + i * 30}" font-size="20" fill="#0f172a">${escapeXml(text)}</text>`)
    .join('\n  ');
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="480" height="560" viewBox="0 0 480 560" font-family="Arial, Helvetica, sans-serif">
  <rect width="480" height="560" rx="20" fill="#ffffff" stroke="#e2e8f0" stroke-width="2"/>
  <rect x="24" y="24" width="432" height="96" rx="14" fill="#f1f5f9"/>
  <text x="44" y="64" font-size="14" fill="#64748b" letter-spacing="1">${escapeXml(kind.toUpperCase())}</text>
  <text x="44" y="96" font-size="22" font-weight="700" fill="#0f172a">${escapeXml(name)}</text>
  ${body}
  <text x="40" y="520" font-size="12" fill="#94a3b8">Gambar contoh untuk demo Kosply.</text>
  ${stamp(480, 560)}
</svg>
`;
  return write(`seed-${stem(name)}.svg`, svg);
};

/**
 * @notice Swaps placeholder `cdn.kosply.test/seed/<file>` URLs for local SVGs.
 * @param {string[]} urls Evidence URLs from a fixture.
 * @param {string} caption Report description, printed on each picture.
 * @returns {string[]} Local URLs.
 */
const localEvidence = (urls, caption) =>
  (urls || []).map((url) => {
    const name = path.basename(new URL(url).pathname).replace(/\.[a-z0-9]+$/i, '');
    return evidenceUrl(name, caption);
  });

module.exports = { ktmUrl, evidenceUrl, localEvidence };
