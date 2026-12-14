getOptions:async function(country,initial){
  const token=this.$store&&this.$store.getters&&this.$store.getters.token;
  const request={token,band:String(this.band),type:String(this.type)};
  this._oemRegulatoryRequest=request;
  this.country_list=[];this.channel_list=[];
  const current=()=>this._oemRegulatoryRequest===request&&!this._isDestroyed&&!this._inactive&&
    String(this.band)===request.band&&String(this.type)===request.type&&
    this.$store&&this.$store.getters&&this.$store.getters.token===token;
  const warn=()=>{if(current())this.$message.error("Current regulatory channels unavailable; refresh configuration.");};
  if(request.band!=="2.4"||request.type!=="2"||typeof token!=="string"||
    !/^[a-f0-9]{32}$/.test(token)||/^0+$/.test(token)){warn();return;}
  try{
    // This read reports the configured regulatory domain, never a proposed country.
    const x=await this.$req.get("/webapi?op=search_ctcode_and_channals");
    if(!current())return;
    if(!x||x.code!=="1"||typeof x.country!=="string"||
      !/^(?:[A-Z]{2})?$/.test(x.country)||!Array.isArray(x.country_list)||
      x.country_list.length!==(x.country?1:0)||(x.country&&x.country_list[0]!==x.country)||
      typeof x.channel!=="string"||!/^(?:auto|[1-9]|1[0-4])?$/.test(x.channel)||
      !Array.isArray(x.channel_list)||x.channel_list.length>14||
      !x.channel_list.every(v=>typeof v==="string"&&/^(?:[1-9]|1[0-4])$/.test(v))||
      new Set(x.channel_list).size!==x.channel_list.length)throw Error("Invalid regulatory inventory");
    this.country_list=x.country_list.slice();
    this.channel_list=x.channel_list.slice();
    // A country selection cannot request a different domain through this operation.
    // Keep the actual configured country and the user's channel selection unchanged.
    if(this.wifi2_data[5]!==x.country)this.$set(this.wifi2_data,5,x.country);
    if(!x.channel_list.length||(!initial&&country!==x.country))warn();
  }catch(e){if(current()){this.country_list=[];this.channel_list=[];warn();}}
}
