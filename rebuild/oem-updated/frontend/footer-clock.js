function (snapshot) {
  const seconds = String(snapshot.systime || '');
  const offset = /^([+-])([01][0-9]|2[0-3])([0-5][0-9])$/.exec(snapshot.utc_offset || '');
  clearInterval(this.timer);
  if (!/^[0-9]{1,10}$/.test(seconds) || !offset) {
    this.footer_value.splice(5, 1, '--');
    return;
  }
  const minutes = (Number(offset[2]) * 60 + Number(offset[3])) * (offset[1] === '-' ? -1 : 1);
  const observed = Number(seconds) * 1000 + minutes * 60000;
  const started = performance.now();
  const zone = ' UTC' + offset[1] + offset[2] + ':' + offset[3];
  const render = () => {
    const stamp = new Date(observed + performance.now() - started).toISOString();
    this.footer_value.splice(5, 1, stamp.slice(0, 19).replace('T', ' ') + zone);
  };
  render();
  this.timer = setInterval(render, 1000);
}
