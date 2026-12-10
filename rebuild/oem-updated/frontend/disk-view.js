({
  data:function(){return {rows:[],busy:false,closed:false,error:""}},
  methods:{
    get_disk:function(){
      var t=this;
      if(t.closed||t.busy)return Promise.resolve();
      t.busy=true;t.rows=[];t.error="";
      return Promise.resolve().then(function(){return t.$req.get("/webapi?op=get_disk")}).then(function(r){
        if(t.closed)return;
        if(!r||r.code!=="1"||!Array.isArray(r.data)||r.data.length!==2)throw Error("Storage inventory unavailable");
        var mounts={};
        var rows=r.data.map(function(x){
          if(!x||!["/overlay","/tmp"].includes(x.disk_mounted)||mounts[x.disk_mounted]||
            !/^[A-Za-z0-9_.-]+$/.test(x.disk_type||"")||
            !/^[0-9]+ KiB$/.test(x.disk_size||"")||
            !/^[0-9]+ KiB$/.test(x.disk_used||"")||
            !/^[0-9]+ KiB$/.test(x.disk_available||"")||
            !/^(100|[0-9]{1,2})%$/.test(x.disk_use_percent||""))throw Error("Invalid storage inventory");
          var size=Number(x.disk_size.split(" ")[0]),used=Number(x.disk_used.split(" ")[0]),avail=Number(x.disk_available.split(" ")[0]);
          if(!Number.isSafeInteger(size)||!Number.isSafeInteger(used)||!Number.isSafeInteger(avail)||size<=0||used>size||avail>size)throw Error("Invalid storage counters");
          mounts[x.disk_mounted]=true;return x;
        });
        t.rows=rows;
      }).catch(function(){if(!t.closed){t.rows=[];t.error="Storage inventory unavailable. Refresh to retry."}}).finally(function(){t.busy=false});
    }
  },
  created:function(){this.get_disk()},
  beforeDestroy:function(){this.closed=true},
  render:function(h){
    var t=this;
    return h("div",[h("h3","Storage inventory"),h("p","Read-only internal storage and RAM filesystem. No unmount or removal actions."),
      h("button",{attrs:{disabled:t.busy,type:"button"},on:{click:t.get_disk}},t.busy?"Refreshing...":"Refresh"),
      t.error?h("p",{attrs:{role:"alert"}},t.error):h("p",t.rows.length?"Native mount inventory":"No inventory available"),
      h("table",[h("thead",[h("tr",["Mount","Filesystem","Total","Used","Available","Usage"].map(function(v){return h("th",v)}))]),
        h("tbody",t.rows.map(function(r){return h("tr",{key:r.disk_mounted},["disk_mounted","disk_type","disk_size","disk_used","disk_available","disk_use_percent"].map(function(k){return h("td",String(r[k]))}))}))])]);
  }
})
