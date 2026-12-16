/**
 * @title Verification API tests (submit + review)
 * @notice Validation units run everywhere; live flows skip without DATABASE_URL.
 */
const { test, describe, before, after } = require('node:test');
const assert = require('node:assert/strict');

const app = require('../../app');
const { validateApplication } = require('../../services/verifications/verification.service');

const hasDb = Boolean(process.env.DATABASE_URL);
let server;
let base;

before(async () => {
  await new Promise((resolve) => {
    server = app.listen(0, resolve);
  });
  base = `http://localhost:${server.address().port}`;
});

after(async () => {
  await new Promise((resolve) => server.close(resolve));
});

const call = async (method, path, body, token) => {
  const res = await fetch(`${base}${path}`, {
    method,
    headers: {
      'content-type': 'application/json',
      ...(token && { authorization: `Bearer ${token}` }),
    },
    ...(body !== undefined && { body: JSON.stringify(body) }),
  });
  return { status: res.status, body: await res.json() };
};

const applicant = (tag) => ({
  email: `${tag}@kosply.test`,
  username: tag,
  name: 'Verify Test',
  password: 'secret123',
  universitas: 'U',
  programStudi: 'P',
});

describe('validateApplication (no DB)', () => {
  test('rejects empty application', () => {
    try {
      validateApplication({});
      assert.fail('must throw');
    } catch (err) {
      assert.equal(err.code, 'VALIDATION');
    }
  });

  const filled = {
    namaLengkap: 'Verify Test',
    universitas: 'U',
    programStudi: 'P',
    ktmImageUrl: 'https://cdn.kosply.test/ktm.png',
  };

  test('accepts a NIM of 8 to 15 digits', () => {
    for (const nim of ['12345678', '1234567890', '253140701111034']) {
      assert.equal(validateApplication({ ...filled, nim }).nim, nim);
    }
  });

  test('rejects a NIM that is too short, too long, or not all digits', () => {
    for (const nim of ['1234567', '1234567890123456', 'NIM12345678', '12345 678']) {
      assert.throws(() => validateApplication({ ...filled, nim }), { code: 'VALIDATION' }, nim);
    }
  });
});

describe('verification live', () => {
  test('submit -> duplicate 409 -> admin approve promotes to SELLER', { skip: !hasDb }, async () => {
    const db = require('../../../db/src/db');
    const tag = `v${Date.now()}`;
    const adminTag = `va${Date.now()}`;
    const app1 = {
      namaLengkap: 'Verify Test',
      nim: String(Date.now()).slice(-12),
      universitas: 'U',
      programStudi: 'P',
      ktmImageUrl: 'https://cdn.kosply.test/ktm.png',
    };
    try {
      const reg = await call('POST', '/api/auth/register', applicant(tag));
      assert.equal(reg.status, 201);
      const token = reg.body.token;

      const sub = await call('POST', '/api/verifications', app1, token);
      assert.equal(sub.status, 201);
      assert.equal(sub.body.item.status, 'PENDING');

      const dup = await call('POST', '/api/verifications', app1, token);
      assert.equal(dup.status, 409);
      assert.equal(dup.body.code, 'VERIFICATION_EXISTS');

      const me = await call('GET', '/api/verifications/me', undefined, token);
      assert.equal(me.status, 200);
      assert.equal(me.body.item.nim, app1.nim);

      await call('POST', '/api/auth/register', applicant(adminTag));
      await db.update('users', { role: 'ADMIN' }, { where: { email: applicant(adminTag).email } });
      const adminLogin = await call('POST', '/api/auth/login', {
        email: applicant(adminTag).email,
        password: 'secret123',
      });
      assert.equal(adminLogin.status, 200);
      const adminToken = adminLogin.body.token;
      const pending = await call('GET', '/api/verifications?status=PENDING', undefined, adminToken);
      assert.equal(pending.status, 200);
      assert.ok(pending.body.items.some((i) => i.userId === reg.body.user.id));

      const reviewed = await call(
        'POST',
        `/api/verifications/${sub.body.item.id}/review`,
        { action: 'APPROVE' },
        adminToken
      );
      assert.equal(reviewed.status, 200);
      assert.equal(reviewed.body.item.status, 'APPROVED');

      const user = await db.selectOne('users', { where: { email: applicant(tag).email } });
      assert.equal(user.role, 'SELLER');
    } finally {
      await db.remove('seller_verifications', { where: { user: { email: applicant(tag).email } } });
      await db.remove('users', { where: { email: applicant(tag).email } });
      await db.remove('users', { where: { email: `${adminTag}@kosply.test` } });
    }
  });

  test('reject needs a reason', { skip: !hasDb }, async () => {
    const db = require('../../../db/src/db');
    const tag = `vr${Date.now()}`;
    const adminTag = `vra${Date.now()}`;
    try {
      const reg = await call('POST', '/api/auth/register', applicant(tag));
      const token = reg.body.token;
      const sub = await call(
        'POST',
        '/api/verifications',
        { namaLengkap: 'X', nim: `9${String(Date.now()).slice(-11)}`, universitas: 'U', programStudi: 'P', ktmImageUrl: 'https://cdn.kosply.test/ktm-x.png' },
        token
      );
      await call('POST', '/api/auth/register', applicant(adminTag));
      await db.update('users', { role: 'ADMIN' }, { where: { email: applicant(adminTag).email } });
      const adminLogin = await call('POST', '/api/auth/login', {
        email: applicant(adminTag).email,
        password: 'secret123',
      });
      const adminToken = adminLogin.body.token;
      const bad = await call('POST', `/api/verifications/${sub.body.item.id}/review`, { action: 'REJECT' }, adminToken);
      assert.equal(bad.status, 400);
      const ok = await call(
        'POST',
        `/api/verifications/${sub.body.item.id}/review`,
        { action: 'REJECT', rejectionReason: 'blurry photo' },
        adminToken
      );
      assert.equal(ok.status, 200);
      assert.equal(ok.body.item.status, 'REJECTED');
    } finally {
      await db.remove('seller_verifications', { where: { user: { email: applicant(tag).email } } });
      await db.remove('users', { where: { email: applicant(tag).email } });
      await db.remove('users', { where: { email: applicant(adminTag).email } });
    }
  });
});
