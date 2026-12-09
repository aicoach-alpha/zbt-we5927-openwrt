get_log:function(){
  var t=this;
  if(t._oemLogClosed||t._oemLogBusy)return Promise.resolve();
  t._oemLogBusy=true;
  return t.$req.get("/webapi?op=get_log_list").then(function(r){
    if(t._oemLogClosed)return;
    if(!r||r.code!=="1"||typeof r.data!=="string")throw Error("Log unavailable");
    var rows=[];
    r.data.split(/\r?\n/).forEach(function(line){
      var m=/^([A-Za-z]{3} +[0-9]{1,2} +[0-9]{2}:[0-9]{2}:[0-9]{2}) +(system|sys|net): +"([^"]*)"$/.exec(line);
      if(m)rows.push({date:m[1],type:m[2]==="system"?"sys":m[2],content:m[3]});
    });
    t.list=rows.slice(-50);
  }).catch(function(){
    if(!t._oemLogClosed)t.list=[];
  }).finally(function(){t._oemLogBusy=false});
}
