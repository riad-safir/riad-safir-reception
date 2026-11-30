// Simple front end. Each tab loads data from /api.

const errorBox = document.getElementById('error');

function showError(message) {
  errorBox.hidden = !message;
  errorBox.textContent = message || '';
}

async function api(path, options) {
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || 'Request failed');
  }
  return data;
}

function money(value) {
  if (value == null) return '—';
  return Number(value).toFixed(2) + ' MAD';
}

function showTab(name) {
  document.querySelectorAll('.tab').forEach((el) => {
    el.classList.toggle('active', el.id === name);
  });
  document.querySelectorAll('nav button').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.tab === name);
  });
  showError('');
  if (name === 'reservations') loadReservations();
  if (name === 'arrivals') loadArrivals();
  if (name === 'new') loadNewForm();
}

document.querySelectorAll('nav button').forEach((btn) => {
  btn.addEventListener('click', () => showTab(btn.dataset.tab));
});

async function init() {
  const today = await api('/api/today');
  document.getElementById('today').textContent = 'Business date: ' + today.today;

  const availForm = document.getElementById('avail-form');
  availForm.check_in.value = today.today;
  const next = new Date(today.today + 'T12:00:00');
  next.setDate(next.getDate() + 2);
  availForm.check_out.value = next.toISOString().slice(0, 10);

  showTab('availability');
}

document.getElementById('avail-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  showError('');
  const form = event.target;
  try {
    const rooms = await api(
      '/api/availability?check_in=' + form.check_in.value +
      '&check_out=' + form.check_out.value
    );
    const box = document.getElementById('avail-result');
    if (rooms.length === 0) {
      box.innerHTML = '<p>No rooms free for that whole stay.</p>';
      return;
    }
    box.innerHTML = `
      <table>
        <thead>
          <tr><th>Room</th><th>Type</th><th>Max guests</th><th>Rate tonight</th></tr>
        </thead>
        <tbody>
          ${rooms.map((r) => `
            <tr>
              <td>${r.room_no}</td>
              <td>${r.type_name}</td>
              <td>${r.max_occupancy}</td>
              <td>${money(r.nightly_rate_mad)}</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    `;
  } catch (err) {
    showError(err.message);
  }
});

async function loadReservations() {
  const list = document.getElementById('res-list');
  const detail = document.getElementById('res-detail');
  detail.innerHTML = '';
  try {
    const rows = await api('/api/reservations');
    list.innerHTML = `
      <table>
        <thead>
          <tr>
            <th>ID</th><th>Guest</th><th>Dates</th><th>Status</th>
            <th>Charge</th><th>Paid</th><th>Balance</th><th></th>
          </tr>
        </thead>
        <tbody>
          ${rows.map((r) => `
            <tr>
              <td>${r.res_id}</td>
              <td>${r.guest_name}</td>
              <td>${r.check_in_date} → ${r.check_out_date}</td>
              <td>${r.status}</td>
              <td>${money(r.charge_mad)}</td>
              <td>${money(r.paid_mad)}</td>
              <td>${money(r.balance_due_mad)}</td>
              <td><button type="button" data-open="${r.res_id}">Open</button></td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    `;
    list.querySelectorAll('[data-open]').forEach((btn) => {
      btn.addEventListener('click', () => openReservation(btn.dataset.open));
    });
  } catch (err) {
    showError(err.message);
  }
}

async function openReservation(id) {
  const detail = document.getElementById('res-detail');
  try {
    const r = await api('/api/reservations/' + id);
    detail.innerHTML = `
      <div class="detail">
        <h3>Reservation #${r.res_id} · ${r.guest_name}</h3>
        <p>Status: <strong>${r.status}</strong></p>
        <p>Stay: ${r.check_in_date} → ${r.check_out_date} (${r.nights} nights)</p>
        <p>Charge ${money(r.charge_mad)} · Paid ${money(r.paid_mad)} · Due ${money(r.balance_due_mad)}</p>
        <p>Deposit needed to confirm: ${money(r.deposit_required_mad)}</p>

        <h4>Rooms</h4>
        <ul>
          ${r.rooms.map((x) => `<li>${x.room_no} · ${x.num_guests} guests · ${money(x.agreed_rate_mad)} / night</li>`).join('')}
        </ul>

        <h4>Payments</h4>
        <ul>
          ${r.payments.length ? r.payments.map((p) =>
            `<li>#${p.payment_id} ${p.payment_date} ${p.payment_method} ${money(p.amount_mad)}</li>`
          ).join('') : '<li>No payments yet</li>'}
        </ul>

        <form id="pay-form" class="actions">
          <input type="hidden" name="res_id" value="${r.res_id}">
          <label>Amount MAD <input name="amount_mad" type="number" step="0.01" min="0.01" required></label>
          <label>Method
            <select name="payment_method">
              <option value="CARD">CARD</option>
              <option value="CASH">CASH</option>
              <option value="TRANSFER">TRANSFER</option>
            </select>
          </label>
          <label>Card brand <input name="card_brand" value="Visa"></label>
          <label>Last 4 <input name="card_last4" value="1111" maxlength="4"></label>
          <label>Auth <input name="auth_code" value="AUTH1"></label>
          <label>Receipt no <input name="receipt_no" value="CASH-1"></label>
          <label>Bank <input name="bank_name" value="CIH Bank"></label>
          <label>Transfer ref <input name="transfer_ref" value="TRF-1"></label>
          <button type="submit">Add payment</button>
        </form>

        <div class="actions" id="status-actions"></div>
      </div>
    `;

    const actions = detail.querySelector('#status-actions');
    const next = {
      pending: ['confirmed', 'cancelled'],
      confirmed: ['checked-in', 'cancelled'],
      'checked-in': ['checked-out'],
    };
    (next[r.status] || []).forEach((status) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = 'Set ' + status;
      btn.addEventListener('click', async () => {
        try {
          await api('/api/reservations/' + r.res_id + '/status', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status }),
          });
          await openReservation(r.res_id);
          await loadReservations();
        } catch (err) {
          showError(err.message);
        }
      });
      actions.appendChild(btn);
    });

    detail.querySelector('#pay-form').addEventListener('submit', async (event) => {
      event.preventDefault();
      const form = event.target;
      const method = form.payment_method.value;
      const payload = {
        amount_mad: Number(form.amount_mad.value),
        payment_method: method,
        card_brand: form.card_brand.value,
        card_last4: form.card_last4.value,
        auth_code: form.auth_code.value,
        receipt_no: form.receipt_no.value,
        currency_code: 'MAD',
        amount_in_currency: Number(form.amount_mad.value),
        bank_name: form.bank_name.value,
        transfer_ref: form.transfer_ref.value,
      };
      try {
        await api('/api/reservations/' + r.res_id + '/payments', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        await openReservation(r.res_id);
        await loadReservations();
      } catch (err) {
        showError(err.message);
      }
    });
  } catch (err) {
    showError(err.message);
  }
}

async function loadArrivals() {
  const box = document.getElementById('arrival-list');
  try {
    const rows = await api('/api/arrivals');
    if (rows.length === 0) {
      box.innerHTML = '<p>No confirmed arrivals for today.</p>';
      return;
    }
    box.innerHTML = `
      <table>
        <thead>
          <tr><th>ID</th><th>Guest</th><th>Rooms</th><th>Balance due</th></tr>
        </thead>
        <tbody>
          ${rows.map((r) => `
            <tr>
              <td>${r.res_id}</td>
              <td>${r.guest_name}</td>
              <td>${r.room_nos}</td>
              <td>${money(r.balance_due_mad)}</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    `;
  } catch (err) {
    showError(err.message);
  }
}

async function loadNewForm() {
  const guestSelect = document.querySelector('#new-form [name="guest_id"]');
  const roomSelect = document.querySelector('#new-form [name="room_id"]');
  const today = await api('/api/today');
  const form = document.getElementById('new-form');
  form.check_in_date.value = today.today;
  const next = new Date(today.today + 'T12:00:00');
  next.setDate(next.getDate() + 2);
  form.check_out_date.value = next.toISOString().slice(0, 10);

  const guests = await api('/api/guests');
  guestSelect.innerHTML = guests.map((g) =>
    `<option value="${g.guest_id}">${g.first_name} ${g.last_name}</option>`
  ).join('');

  const rooms = await api('/api/rooms');
  roomSelect.innerHTML = rooms.map((r) =>
    `<option value="${r.room_id}">${r.room_no} · ${r.type_name}</option>`
  ).join('');
}

document.getElementById('guest-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  showError('');
  const form = event.target;
  try {
    await api('/api/guests', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        first_name: form.first_name.value,
        last_name: form.last_name.value,
        email: form.email.value,
        phone: form.phone.value,
      }),
    });
    form.reset();
    await loadNewForm();
    document.getElementById('new-msg').textContent = 'Guest saved.';
  } catch (err) {
    showError(err.message);
  }
});

document.getElementById('new-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  showError('');
  const form = event.target;
  try {
    const created = await api('/api/reservations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        guest_id: Number(form.guest_id.value),
        check_in_date: form.check_in_date.value,
        check_out_date: form.check_out_date.value,
        channel: form.channel.value,
        rooms: [{
          room_id: Number(form.room_id.value),
          num_guests: Number(form.num_guests.value),
        }],
      }),
    });
    document.getElementById('new-msg').textContent =
      'Saved pending reservation #' + created.res_id;
    showTab('reservations');
  } catch (err) {
    showError(err.message);
  }
});

init().catch((err) => showError(err.message));
