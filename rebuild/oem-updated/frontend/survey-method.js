function () {
  if (this.surveyPending) return;
  this.info_data = [];
  if (this.selected !== undefined && String(this.selected) !== "2") {
    this.$message.error("Only 2.4 GHz surveys are supported.");
    return;
  }
  var view = this, loading = this.createLoading();
  this.surveyPending = true;
  function finish() {
    view.surveyPending = false;
    if ("toLoadType" in view) view.toLoadType = false;
    loading.close();
  }
  return Promise.resolve().then(function () {
    return view.$req.get("/webapi?op=site_survey", {
      params: {wifimode: "2"}, timeout: 25000
    });
  }).then(function (reply) {
    if (!reply || reply.code !== "1" || !Array.isArray(reply.data) || reply.data.length > 100)
      throw Error("Survey unavailable");
    view.info_data = reply.data.map(function (row) {
      if (!row || typeof row.ssid !== "string" ||
          !/^([0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(row.bssid) ||
          !/^(?:[1-9]|1[0-4])$/.test(row.channel) || typeof row.enc !== "string")
        throw Error("Invalid survey row");
      var signal = row.signal;
      if (signal !== "" && (typeof signal !== "string" || !/^-?\d+(\.\d+)?$/.test(signal)))
        throw Error("Invalid signal");
      return Object.assign({}, row, {signal: signal === "" ? "" : view.transferSignal(Number(signal))});
    });
  }).catch(function () {
    view.info_data = [];
    view.$message.error("Wi-Fi survey unavailable.");
  }).then(finish, function (error) { finish(); throw error; });
}
