handle_user:function(action, menu) {
  menu.show = false;
  if (String(action) === '2') {
    return this.$store.dispatch('user/logout').then(() => this.$router.push({path:'/login'}));
  }
  if (String(action) !== '1' || this._rotatingPassword) return;
  this.close_dialog();
  if (location.protocol !== 'https:' || !this.passwordSession()) {
    this.$message.warning('Sign in over HTTPS to change the administrator password.');
    return;
  }
  this.show_dialog = true;
},
passwordSession:function() {
  const token = this.$store.getters.token;
  return typeof token === 'string' && /^[0-9a-f]{32}$/.test(token) && !/^0+$/.test(token) ? token : '';
},
close_dialog:function() {
  Object.assign(this, {show_dialog:false, old_password:'', new_password:'', confirm_password:'', notice_change:''});
},
handle_confirm:async function() {
  const token = this.passwordSession();
  if (!this.show_dialog || this._rotatingPassword || location.protocol !== 'https:' || !token) return;
  const current = this.old_password, password = this.new_password;
  if (!current || current.includes('\0') || new TextEncoder().encode(current).length > 512 ||
      typeof password !== 'string' || password.length < 12 || password.length > 63 ||
      /[^ -~]/.test(password) || current === password || password !== this.confirm_password) {
    this.notice_change = 'Enter the current password and confirm a different password of 12–63 printable ASCII characters.';
    return;
  }
  const abort = new AbortController();
  this._rotatingPassword = true;
  Object.assign(this, {old_password:'', new_password:'', confirm_password:'', notice_change:''});
  const timer = setTimeout(() => abort.abort(), 15000);
  try {
    const response = await fetch('/ubus', {
      method:'POST', credentials:'omit', redirect:'error', mode:'same-origin', cache:'no-store',
      headers:{'Content-Type':'application/json'}, signal:abort.signal,
      body:JSON.stringify({jsonrpc:'2.0', id:1, method:'call', params:[
        token, 'rpc-sys', 'password_set', {user:'root', current, password}
      ]})
    });
    if (!response.ok) throw Error();
    const reply = await response.json();
    if (!reply || reply.jsonrpc !== '2.0' || reply.id !== 1 || !Array.isArray(reply.result)) throw Error();
    if (reply.result[0] === 6 || reply.result[0] === 2) {
      if (this.passwordSession() === token) this.notice_change = 'Password change denied. Check your credentials and session.';
      return;
    }
    if (reply.result[0] !== 0) throw Error();
    if (this.passwordSession() !== token) return;
    this.$message.success(this.$t('notification.changePwdSuccess'));
  } catch (_) {
    if (this.passwordSession() !== token) return;
    this.$message.warning('The result could not be confirmed. Sign in again before retrying.');
  } finally {
    clearTimeout(timer);
    this._rotatingPassword = false;
  }
  this.close_dialog();
  await this.$store.dispatch('user/resetToken');
  return this.$router.replace({path:'/login'});
}
