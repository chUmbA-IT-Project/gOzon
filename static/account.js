const $ = id => document.getElementById(id);

async function api(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Ошибка запроса');
  return data;
}

function post(url, data) {
  return api(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
}

const authForm = $('auth-form');
if (authForm) {
  authForm.addEventListener('submit', async event => {
    event.preventDefault();
    const fields = new FormData(authForm);
    const action = event.submitter?.value || 'login';
    try {
      const result = await post('/api/' + action, {login: fields.get('login'), password: fields.get('password')});
      if (action === 'login') {
        window.location.href = '/profile';
      } else {
        $('account-message').textContent = result.message;
      }
    } catch (error) {
      $('account-message').textContent = error.message;
    }
  });
}

async function loadProfile() {
  const {user} = await api('/api/me');
  $('guest').hidden = !!user;
  $('account').hidden = !user;
  if (user) {
    $('username').textContent = user.login;
    $('avatar').hidden = !user.avatar;
    if (user.avatar) $('avatar').src = '/uploads/' + encodeURIComponent(user.avatar);
  }
}

if ($('account')) {
  loadProfile().then(() => { $('account-message').textContent = ''; })
    .catch(error => { $('account-message').textContent = error.message; });

  $('logout').onclick = async () => {
    try {
      await post('/api/logout', {});
      await loadProfile();
      $('account-message').textContent = 'Вы вышли из аккаунта';
    } catch (error) { $('account-message').textContent = error.message; }
  };

  $('avatar-form').onsubmit = async event => {
    event.preventDefault();
    const file = $('avatar-file').files[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      $('account-message').textContent = 'Файл больше 2 МиБ';
      return;
    }
    try {
      const result = await api('/api/avatar', {method: 'POST', body: file});
      event.target.reset();
      await loadProfile();
      $('account-message').textContent = result.message;
    } catch (error) { $('account-message').textContent = error.message; }
  };
}
