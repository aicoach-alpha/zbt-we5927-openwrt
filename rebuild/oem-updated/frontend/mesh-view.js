({
  name:"wifison",
  data:function(){return {rows:[],busy:false,closed:false,error:"",loaded:false}},
  methods:{
    refresh:function(){
      var t=this;
      if(t.closed||t.busy)return Promise.resolve();
      t.busy=true;t.rows=[];t.error="";t.loaded=false;
      return Promise.resolve().then(function(){return t.$req.get("/webapi?op=get_mesh_topology")}).then(function(r){
        if(t.closed)return;
        if(!r||r.code!=="1"||r.topology_verified!=="false"||r.configuration_supported!=="0"||
           !Array.isArray(r.data)||r.data.length>8||Number(r.interface_count)!==r.data.length||
           r.state!==(r.data.length?"mesh_interface_observed":"no_mesh_interface"))throw Error("Mesh inventory unavailable");
        var seen=new Set();
        t.rows=r.data.map(function(x){
          if(!x||typeof x.interface!=="string"||!/^[A-Za-z0-9_][A-Za-z0-9_.-]{0,14}$/.test(x.interface)||seen.has(x.interface)||
             x.type!=="mesh_point"||x.peer_connectivity_verified!=="false"||
             typeof x.observed_station_count!=="string"||!/^([0-9]{1,6})?$/.test(x.observed_station_count))throw Error("Invalid mesh inventory");
          seen.add(x.interface);
          return {name:x.interface,count:x.observed_station_count===""?"Unknown":x.observed_station_count};
        });
        t.loaded=true;
      }).catch(function(){if(!t.closed){t.rows=[];t.error="Mesh inventory unavailable. Refresh to retry."}}).finally(function(){t.busy=false});
    }
  },
  created:function(){this.refresh()},
  beforeDestroy:function(){this.closed=true},
  render:function(h){
    var t=this;
    return h("div",[h("h3","Native mesh observation"),h("p","Read-only interface inventory. Peer connectivity and topology are not verified."),
      h("button",{attrs:{disabled:t.busy,type:"button"},on:{click:t.refresh}},t.busy?"Refreshing...":"Refresh"),
      t.error?h("p",{attrs:{role:"alert"}},t.error):h("p",t.loaded&&!t.rows.length?"No mesh interface observed.":"Observed mesh interfaces"),
      h("ul",t.rows.map(function(r){return h("li",{key:r.name},r.name+": "+r.count+" observed stations")}))]);
  }
})
