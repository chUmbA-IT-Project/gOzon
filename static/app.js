const $ = id => document.getElementById(id);
let products = [];

async function api(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Ошибка запроса');
  return data;
}
function post(url, data) {
  return api(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
}
function money(value) { return new Intl.NumberFormat('ru-RU').format(value) + ' ₽'; }

async function updateAuthButtons() {
  try {
    const {user} = await api('/api/me');
    $('login-link').hidden = !!user;
    $('logout-button').hidden = !user;
  } catch (error) {
    console.error('Не удалось проверить вход:', error);
    $('login-link').hidden = false;
    $('logout-button').hidden = true;
  }
}

$('logout-button').onclick = async () => {
  try {
    await post('/api/logout', {});
    await updateAuthButtons();
  } catch (error) {
    alert('Не удалось выйти: ' + error.message);
  }
};

window.addEventListener('pageshow', updateAuthButtons);

function renderProducts() {
  const query = $('search').value.toLowerCase().trim();
  const visible = products.filter(product => product.name.toLowerCase().includes(query));
  $('product-count').textContent = 'Товаров: ' + visible.length;
  $('products').replaceChildren();
  for (const product of visible) {
    const card = document.createElement('article');
    card.className = 'product';
    const image = document.createElement('div'); image.className = 'product-image'; image.textContent = product.icon;
    const name = document.createElement('h3'); name.textContent = product.name;
    const price = document.createElement('p'); price.className = 'price'; price.textContent = money(product.price);
    const button = document.createElement('button'); button.textContent = 'Купить учебно';
    button.onclick = async () => {
      try { const result = await post('/api/buy', {id: product.id}); alert(result.message); await loadChart(); }
      catch (error) { alert(error.message); }
    };
    card.append(image, name, price, button); $('products').append(card);
  }
}
$('search').addEventListener('input', renderProducts);
async function loadChart() {
  try {
    const rows = await api('/api/sales');
    const max = Math.max(1, ...rows.map(row => row.total));
    $('chart').replaceChildren();
    for (const row of rows) {
      const wrapper = document.createElement('div'); wrapper.className = 'bar-wrap';
      const value = document.createElement('div'); value.className = 'bar-value'; value.textContent = row.total;
      const bar = document.createElement('div'); bar.className = 'bar'; bar.style.height = (row.total / max * 130) + 'px';
      const label = document.createElement('div'); label.className = 'bar-label'; label.textContent = row.day.slice(5).split('-').reverse().join('.');
      wrapper.append(value, bar, label); $('chart').append(wrapper);
    }
    $('chart-status').textContent = 'Обновлено: ' + new Date().toLocaleTimeString('ru-RU');
  } catch (error) { $('chart-status').textContent = 'Не удалось загрузить график: ' + error.message; }
}
function addMessage(text, className) {
  const message = document.createElement('div'); message.className = className; message.textContent = text;
  $('messages').append(message); $('messages').scrollTop = $('messages').scrollHeight;
}
const socket = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
socket.onopen = () => { $('chat-status').textContent = 'Подключено'; };
socket.onmessage = event => addMessage(event.data, 'bot-message');
socket.onclose = () => { $('chat-status').textContent = 'Соединение закрыто. Обновите страницу.'; };
socket.onerror = () => { $('chat-status').textContent = 'Ошибка подключения'; };
$('chat-form').onsubmit = event => {
  event.preventDefault();
  const text = $('chat-input').value.trim();
  if (!text || socket.readyState !== WebSocket.OPEN) return;
  socket.send(text); addMessage(text, 'user-message'); $('chat-input').value = '';
};
api('/api/products').then(data => { products = data; renderProducts(); }).catch(error => { $('products').textContent = error.message; });
loadChart();
setInterval(loadChart, 30000);
