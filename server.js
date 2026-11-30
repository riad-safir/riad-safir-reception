// Small Node server for MyRiad.
// Talks to PostgreSQL and serves the files in public/.

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import pg from 'pg';

// Keep SQL dates as YYYY-MM-DD text instead of JS Date objects.
pg.types.setTypeParser(1082, (value) => value);

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const publicDir = path.join(__dirname, 'public');
const port = Number(process.env.PORT || 3000);

// Local default uses the Postgres Unix socket (peer auth, no password).
// Set DATABASE_URL if you connect another way.
const pool = process.env.DATABASE_URL
  ? new pg.Pool({ connectionString: process.env.DATABASE_URL })
  : new pg.Pool({
      host: process.env.PGHOST || '/var/run/postgresql',
      port: process.env.PGPORT ? Number(process.env.PGPORT) : undefined,
      database: process.env.PGDATABASE || 'myriad',
      user: process.env.PGUSER || process.env.USER || 'hajji',
      password: process.env.PGPASSWORD,
    });

async function query(sql, params = []) {
  const client = await pool.connect();
  try {
    await client.query('SET search_path TO myriad, pg_catalog');
    return await client.query(sql, params);
  } finally {
    client.release();
  }
}

async function readBody(req) {
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  if (chunks.length === 0) return {};
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}

function sendJson(res, status, data) {
  const body = JSON.stringify(data);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(body),
  });
  res.end(body);
}

function sendFile(res, filePath) {
  const ext = path.extname(filePath);
  const types = {
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
  };
  fs.readFile(filePath, (err, data) => {
    if (err) {
      res.writeHead(404);
      res.end('Not found');
      return;
    }
    res.writeHead(200, { 'Content-Type': types[ext] || 'text/plain' });
    res.end(data);
  });
}

async function handleApi(req, res, url) {
  try {
    if (req.method === 'GET' && url.pathname === '/api/today') {
      const { rows } = await query('SELECT business_today() AS today');
      return sendJson(res, 200, rows[0]);
    }

    if (req.method === 'GET' && url.pathname === '/api/rooms') {
      const { rows } = await query(`
        SELECT r.room_id, r.room_no, r.room_name, t.type_name, t.max_occupancy
        FROM room r
        JOIN room_type t ON t.room_type_id = r.room_type_id
        ORDER BY r.room_no
      `);
      return sendJson(res, 200, rows);
    }

    if (req.method === 'GET' && url.pathname === '/api/guests') {
      const { rows } = await query(`
        SELECT guest_id, first_name, last_name, email, phone
        FROM guest
        ORDER BY last_name, first_name
      `);
      return sendJson(res, 200, rows);
    }

    if (req.method === 'GET' && url.pathname === '/api/availability') {
      const checkIn = url.searchParams.get('check_in');
      const checkOut = url.searchParams.get('check_out');
      if (!checkIn || !checkOut) {
        return sendJson(res, 400, { error: 'Need check_in and check_out dates.' });
      }
      const { rows } = await query(
        'SELECT * FROM rooms_available($1::date, $2::date)',
        [checkIn, checkOut]
      );
      return sendJson(res, 200, rows);
    }

    if (req.method === 'GET' && url.pathname === '/api/arrivals') {
      const { rows } = await query('SELECT * FROM expected_arrivals()');
      return sendJson(res, 200, rows);
    }

    if (req.method === 'GET' && url.pathname === '/api/reservations') {
      const { rows } = await query(`
        SELECT
          r.res_id,
          r.status,
          r.check_in_date,
          r.check_out_date,
          r.channel,
          g.first_name || ' ' || g.last_name AS guest_name,
          f.charge_mad,
          f.paid_mad,
          f.balance_due_mad
        FROM reservation r
        JOIN guest g ON g.guest_id = r.guest_id
        JOIN reservation_financials f ON f.res_id = r.res_id
        ORDER BY r.res_id
      `);
      return sendJson(res, 200, rows);
    }

    if (req.method === 'GET' && url.pathname.startsWith('/api/reservations/')) {
      const id = Number(url.pathname.split('/').pop());
      const booking = await query(`
        SELECT
          r.*,
          g.first_name || ' ' || g.last_name AS guest_name,
          f.nights,
          f.room_count,
          f.charge_mad,
          f.paid_mad,
          f.deposit_required_mad,
          f.balance_due_mad
        FROM reservation r
        JOIN guest g ON g.guest_id = r.guest_id
        JOIN reservation_financials f ON f.res_id = r.res_id
        WHERE r.res_id = $1
      `, [id]);
      if (booking.rows.length === 0) {
        return sendJson(res, 404, { error: 'Reservation not found.' });
      }
      const rooms = await query(`
        SELECT rr.room_id, rm.room_no, rr.num_guests, rr.agreed_rate_mad
        FROM room_reservation rr
        JOIN room rm ON rm.room_id = rr.room_id
        WHERE rr.res_id = $1
        ORDER BY rm.room_no
      `, [id]);
      const payments = await query(`
        SELECT payment_id, payment_date, amount_mad, payment_method
        FROM payment
        WHERE res_id = $1
        ORDER BY payment_id
      `, [id]);
      return sendJson(res, 200, {
        ...booking.rows[0],
        rooms: rooms.rows,
        payments: payments.rows,
      });
    }

    if (req.method === 'POST' && url.pathname === '/api/guests') {
      const body = await readBody(req);
      const { rows } = await query(`
        INSERT INTO guest (first_name, last_name, email, phone, nationality)
        VALUES ($1, $2, $3, $4, $5)
        RETURNING guest_id, first_name, last_name
      `, [
        body.first_name,
        body.last_name,
        body.email || null,
        body.phone || null,
        body.nationality || null,
      ]);
      return sendJson(res, 201, rows[0]);
    }

    if (req.method === 'POST' && url.pathname === '/api/reservations') {
      const body = await readBody(req);
      const client = await pool.connect();
      try {
        await client.query('BEGIN');
        await client.query('SET LOCAL search_path TO myriad, pg_catalog');

        const booking = await client.query(`
          INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel, special_requests)
          VALUES ($1, $2::date, $3::date, $4, $5)
          RETURNING res_id
        `, [
          body.guest_id,
          body.check_in_date,
          body.check_out_date,
          body.channel || 'Direct',
          body.special_requests || null,
        ]);
        const resId = booking.rows[0].res_id;

        for (const line of body.rooms || []) {
          await client.query('SELECT assert_occupancy($1, $2)', [line.room_id, line.num_guests]);
          const rate = await client.query(`
            SELECT rate_for_date(r.room_type_id, business_today()) AS rate
            FROM room r
            WHERE r.room_id = $1
          `, [line.room_id]);
          if (!rate.rows[0]?.rate) {
            throw Object.assign(new Error('No rate for this room today.'), { code: '23514' });
          }
          await client.query(`
            INSERT INTO room_reservation (res_id, room_id, num_guests, agreed_rate_mad)
            VALUES ($1, $2, $3, $4)
          `, [resId, line.room_id, line.num_guests, rate.rows[0].rate]);
        }

        await client.query('COMMIT');
        return sendJson(res, 201, { res_id: resId });
      } catch (err) {
        await client.query('ROLLBACK');
        throw err;
      } finally {
        client.release();
      }
    }

    if (req.method === 'POST' && url.pathname.match(/^\/api\/reservations\/\d+\/payments$/)) {
      const id = Number(url.pathname.split('/')[3]);
      const body = await readBody(req);
      const client = await pool.connect();
      try {
        await client.query('BEGIN');
        await client.query('SET LOCAL search_path TO myriad, pg_catalog');

        const pay = await client.query(`
          INSERT INTO payment (res_id, amount_mad, payment_method)
          VALUES ($1, $2, $3)
          RETURNING payment_id
        `, [id, body.amount_mad, body.payment_method]);
        const paymentId = pay.rows[0].payment_id;

        if (body.payment_method === 'CARD') {
          await client.query(`
            INSERT INTO card_payment (payment_id, card_brand, card_last4, auth_code)
            VALUES ($1, $2, $3, $4)
          `, [paymentId, body.card_brand, body.card_last4, body.auth_code]);
        } else if (body.payment_method === 'CASH') {
          await client.query(`
            INSERT INTO cash_payment (payment_id, currency_code, amount_in_currency, receipt_no)
            VALUES ($1, $2, $3, $4)
          `, [paymentId, body.currency_code || 'MAD', body.amount_in_currency || body.amount_mad, body.receipt_no]);
        } else if (body.payment_method === 'TRANSFER') {
          await client.query(`
            INSERT INTO transfer_payment (payment_id, bank_name, transfer_ref)
            VALUES ($1, $2, $3)
          `, [paymentId, body.bank_name, body.transfer_ref]);
        } else {
          throw Object.assign(new Error('Use CARD CASH or TRANSFER.'), { code: '23514' });
        }

        await client.query('COMMIT');
        return sendJson(res, 201, { payment_id: paymentId });
      } catch (err) {
        await client.query('ROLLBACK');
        throw err;
      } finally {
        client.release();
      }
    }

    if (req.method === 'POST' && url.pathname.match(/^\/api\/reservations\/\d+\/status$/)) {
      const id = Number(url.pathname.split('/')[3]);
      const body = await readBody(req);
      const { rows } = await query(
        'SELECT * FROM set_reservation_status($1, $2)',
        [id, body.status]
      );
      return sendJson(res, 200, rows[0]);
    }

    return sendJson(res, 404, { error: 'Unknown API route.' });
  } catch (err) {
    console.error(err);
    const message = err.message || 'Server error';
    const status = err.code && String(err.code).startsWith('23') ? 400 : 500;
    return sendJson(res, status, { error: message });
  }
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`);

  if (url.pathname.startsWith('/api/')) {
    return handleApi(req, res, url);
  }

  const filePath = url.pathname === '/'
    ? path.join(publicDir, 'index.html')
    : path.join(publicDir, path.normalize(url.pathname).replace(/^(\.\.[/\\])+/, ''));

  return sendFile(res, filePath);
});

server.listen(port, () => {
  console.log(`MyRiad running at http://127.0.0.1:${port}`);
});
