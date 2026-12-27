#!/usr/bin/env python3
"""Produce a separate, incomplete OEM Updated package staging tree.

No flash, signing, installation or deployment. Only verified static OEM assets
and reviewed modern adapter code enter the package. A local vendor image is
required; never consume a router dump or publish vendor files in Git.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from stage_oem_ui import STATIC, API, SQ_OFFSET, prepare, OEM_SHA, OPENWRT_BASE

PUBLIC_SHA = "80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9"
ASSET_DIGEST = "d0d7c7c3b81557398f56ad5802f9113d2b0512722c10de4a76e0bdc97bef7c58"
HERE = Path(__file__).resolve().parent
APP = "www/assets/js/app.d4300432.js"
REPLACEMENTS = (
    ('function i(e){return Object(l["a"])({url:"/webapi?op=login",method:"get",params:e})}',
     'function i(e){if(location.protocol!=="https:")return Promise.reject(Error("HTTPS required"));return fetch("/ubus",{method:"POST",redirect:"error",mode:"same-origin",credentials:"omit",headers:{"Content-Type":"application/json"},cache:"no-store",body:JSON.stringify({jsonrpc:"2.0",id:1,method:"call",params:["00000000000000000000000000000000","session","login",{username:e.username,password:e.password,timeout:300}]})}).then(function(r){if(!r.ok)throw Error("Login failed");return r.json()}).then(function(r){if(!r.result||r.result[0]!==0||!r.result[1]||!/^[a-f0-9]{32}$/.test(r.result[1].ubus_rpc_session)||r.result[1].ubus_rpc_session==="00000000000000000000000000000000")throw Error("Login failed");return {code:"1",reason:"success",access_token:r.result[1].ubus_rpc_session,wifi_type:"2"}})}'),
    ('a={access_token:t,t:new Date};return e.params?Object.assign(e.params,a):e.params=a,e',
     'a={t:new Date};return e.headers=e.headers||{},t&&(e.headers["X-OEM-Session"]=t),e.params?Object.assign(e.params,a):e.params=a,e'),
    ('console.log("时区",parseInt(a.data.timezone)),e&&e(parseInt(a.data.timezone))',
     'e&&e(a.data)'),
    ('function(t){e.timer=setInterval((function(){e.footer_value.splice(5,1,"20"+e.dateFormat(e.get_gmt(-t),"YYYY-MM-DD hh:mm:ss"))}),1e3)}',
     '(' + (HERE / "frontend/footer-clock.js").read_text().strip() + ').bind(this)'),
    # Bind the original dialog to the restricted rpcd provider over HTTPS.
    ('handle_user:function(e,t){var a=this;console.log(t),t.show=!1,1==e?this.show_dialog=!0:2==e&&this.$store.dispatch("user/logout").then((function(e){a.$message(a.$t("notification.logoutSuccess")),a.$router.push({path:"/login",query:{redirect:a.$route.fullPath}})}))},close_dialog:function(){this.show_dialog=!1},handle_confirm:function(){var e=this;if(!this.verify_password(this.new_password))if(this.new_password==this.confirm_password){if(this.new_password.length<5)return void(this.notice_change=this.$t("notification.pwdShort"));this.$req.post("/webapi?op=change_password",{role:p.a.get("ROLE"),oldpassword:this.old_password,newpassword:this.new_password}).then((function(t){t.code;e.show_dialog=!1,e.$message.success(e.$t("notification.changePwdSuccess")),Object.assign(e,{old_password:"",new_password:"",confirm_password:""})}),(function(t){e.notice_change=e.$t("notification.oldpwderr"),e.$message.error(e.$t("notification.oldpwderr"))}))}else this.notice_change=this.$t("notification.confirm_pwderr")}',
     (HERE / "frontend/password-dialog-methods.js").read_text().strip()),
    *((f'attrs:{{type:"text"}},domProps:{{value:e.{field}}}',
       f'attrs:{{type:"password",autocomplete:"{purpose}"}},domProps:{{value:e.{field}}}')
      for field, purpose in (("old_password","current-password"),("new_password","new-password"),
                             ("confirm_password","new-password"))),
    # Keep the authenticated session path, without logging the rpcd token or
    # copying the submitted password into the OEM global Vuex state.
    ('username:"admin",password:"admin"', 'username:"admin",password:""'),
    ('var a=t.username,l=t.password;e.username=a,e.password=l', 'e.username=t.username'),
    ('console.log(l);var i=l.access_token;', 'var i=l.access_token;'),
    ('url:"/webapi/login?op=logout",method:"get"', 'url:"/webapi?op=logout",method:"post"'),
    ('method:"get",params:{token:e}', 'method:"get"'),
    # Never persist or hydrate authenticated Vuex state or the native session token.
    ('var l=a("a78e"),i=a.n(l),n="AC_TOKEN";function o(e){return i.a.set(n,e)}function r(){return i.a.get(n)}function s(){return i.a.remove(n)}', 'var l=a("a78e"),i=a.n(l),n="AC_TOKEN",v;try{i.a.remove(n)}catch(e){}function o(e){v=typeof e==="string"&&/^[a-f0-9]{32}$/.test(e)&&e!=="00000000000000000000000000000000"?e:void 0}function r(){return v}function s(){v=void 0;try{i.a.remove(n)}catch(e){}}'),
    ('sessionStorage.getItem("store")&&(this.$store.replaceState(Object.assign({},this.$store.state,JSON.parse(sessionStorage.getItem("store")))),this.$store.commit("user/RESET_STATE"))', '(function(){try{sessionStorage.removeItem("store")}catch(e){}})()'),
    ('sessionStorage.setItem("store",JSON.stringify(e.$store.state))', 'sessionStorage.removeItem("store")'),
)
MAKEFILE = """include $(TOPDIR)/rules.mk
PKG_NAME:=oem-updated-ui-dev
PKG_VERSION:=0.1
PKG_RELEASE:=11
include $(INCLUDE_DIR)/package.mk
define Package/oem-updated-ui-dev
  SECTION:=admin
  CATEGORY:=Administration
  TITLE:=ZBT OEM Updated UI development package
  DEPENDS:=+uhttpd +uhttpd-mod-ubus +rpcd +libubox +libustream-mbedtls +px5g-mbedtls +veci-v2-runtime +veci-v2-sms +veci-v2-ipv6 +veci-v2-package-manager +coreutils-timeout +ip-tiny +firewall4
endef
define Build/Compile
endef
define Package/oem-updated-ui-dev/install
	$(INSTALL_DIR) $(1)/www
	$(CP) ./files/www/. $(1)/www/
	$(INSTALL_DIR) $(1)/usr/libexec/oem-updated $(1)/usr/share/rpcd/acl.d
	$(INSTALL_BIN) ./files/usr/libexec/oem-updated/read-only-adapter $(1)/usr/libexec/oem-updated/read-only-adapter
	$(INSTALL_BIN) ./files/usr/libexec/oem-updated/write-adapter $(1)/usr/libexec/oem-updated/write-adapter
	$(INSTALL_BIN) ./files/usr/libexec/oem-updated/diagnostics-adapter $(1)/usr/libexec/oem-updated/diagnostics-adapter
	$(INSTALL_BIN) ./files/usr/libexec/oem-updated/home-adapter $(1)/usr/libexec/oem-updated/home-adapter
	$(INSTALL_BIN) ./files/usr/libexec/oem-updated/shared-backup $(1)/usr/libexec/oem-updated/shared-backup
	$(INSTALL_BIN) ./files/usr/libexec/oem-updated/shared-verify $(1)/usr/libexec/oem-updated/shared-verify
	$(INSTALL_DATA) ./files/usr/share/rpcd/acl.d/oem-updated.json $(1)/usr/share/rpcd/acl.d/oem-updated.json
	$(INSTALL_BIN) ./files/www/cgi-bin/webapi $(1)/www/cgi-bin/webapi
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./files/etc/uci-defaults/97-oem-updated-https $(1)/etc/uci-defaults/97-oem-updated-https
endef
$(eval $(call BuildPackage,oem-updated-ui-dev))
"""
def sha(data):
    return hashlib.sha256(data).hexdigest()

def route_oem_cgi(www):
    """Route every known OEM CGI URL to the installed modern gateway."""
    count = 0
    for path in sorted(www.rglob("*")):
        if not path.is_file() or path.suffix not in (".js", ".html"):
            continue
        original = path.read_text()
        code = original
        for legacy in ('"/webapi/webapi?', '"/webapi/?', '"/webapi?',
                       "'/webapi/webapi?", "'/webapi/?", "'/webapi?"):
            count += code.count(legacy)
            code = code.replace(legacy, legacy[0] + "/cgi-bin/webapi?")
        if any(x in code for x in ('"/webapi', "'/webapi")):
            raise ValueError("unmapped OEM CGI URL: " + str(path))
        if code != original:
            path.write_text(code)
            if path.suffix == ".js":
                subprocess.run(["node", "--check", str(path)], check=True)
    return count

def stage(image, out):
    data = image.read_bytes()
    image_digest = sha(data)
    if (image_digest, len(data)) not in {(OEM_SHA, 7536644), (PUBLIC_SHA, 7471108)}:
        raise ValueError("unverified OEM reference refused")
    if data[SQ_OFFSET:SQ_OFFSET+4] != b"hsqs" or out.exists():
        raise ValueError("invalid image or output exists")
    with tempfile.TemporaryDirectory(prefix="oem-updated-") as td:
        tmp = Path(td)
        root = tmp / "root"
        subprocess.run(["unsquashfs", "-no-progress", "-offset", str(SQ_OFFSET),
                        "-d", str(root), str(image.resolve()), *STATIC, API], check=True)
        m = prepare(root, tmp / "preview")
        asset_digest = sha("".join("/"+x["path"]+" "+x["sha256"]+"\n"
                                   for x in m["assets"]).encode())
        if asset_digest != ASSET_DIGEST:
            raise ValueError("reference assets differ")
        pkg = tmp / "oem-updated-ui-dev"
        files = pkg / "files"
        shutil.copytree(tmp / "preview/preview/www", files / "www")
        from frontend.menu_policy import apply_menu_policy
        # Both profiles use the same board-specific capability policy.
        for profile in ("menu_conf.json", "menu_conf1.json"):
            profile_path = files / "www" / profile
            menu = apply_menu_policy(json.loads(profile_path.read_text()))
            profile_path.write_text(json.dumps(menu, indent=2) + "\n")
        # Bookmarks can load either retired cloud page even when both menus hide it.
        # Keep its webpack module identity so saved routes render locally.
        cloud_routes = (
            ("chunk-2d213e6a.55213edf.js", "chunk-2d213e6a", "af3b"),
            ("chunk-2d0ac0aa.35b5718e.js", "chunk-2d0ac0aa", "189f"),
        )
        for filename, chunk, module in cloud_routes:
            asset = files / "www/assets/js" / filename
            # The complete vendor asset set has already passed ASSET_DIGEST above.
            notice = "Cloud management is unavailable on this firmware."
            asset.write_text(
                '(window.webpackJsonp = window.webpackJsonp || []).push([['
                + json.dumps(chunk) + '], {' + json.dumps(module)
                + ': function(module, exports, require) { require.r(exports);'
                + ' exports.default = { render: function(h) { return h("p", '
                + json.dumps(notice) + '); } }; } }]);\n'
            )
        app = files / APP
        original = app.read_text()
        code = original
        for old, new in REPLACEMENTS:
            if code.count(old) != 1:
                raise ValueError("unexpected frontend transport anchor")
            code = code.replace(old, new)
        # Language is a browser preference, not a privileged router mutation.
        language_old = 'setLang:function(e){var t=this;this.$req.get("webapi?op=language_set&language="+e).then((function(a){t.$i18n.locale=e,localStorage.removeItem("lang"),localStorage.setItem("lang",e),localStorage.setItem("numberSum","1"),window.location.reload()}))}'
        language_new = 'setLang:function(e){if(["zh","en","fr","id","vi","th","de","kr","ru"].indexOf(e)<0)return;this.$i18n.locale=e;localStorage.setItem("lang",e);localStorage.setItem("numberSum","1");window.location.reload()}'
        lang_get = 'this.$req.get("/webapi?op=language_get").then((function(t){if(t.language&&""!=t.language)'
        lang_local = 'Promise.resolve({language:(["zh","en","fr","id","vi","th","de","kr","ru"].indexOf(localStorage.getItem("lang"))>=0?localStorage.getItem("lang"):"")}).then((function(t){if(t.language&&""!=t.language)'
        for old,new in ((language_old,language_new),(lang_get,lang_local),('localStorage.setItem("en","en")','localStorage.setItem("lang","en")')):
            if code.count(old)!=1:
                raise ValueError("OEM language preference anchor changed")
            code=code.replace(old,new)
        # Original maintenance menu must link to the reviewed controls, not
        # obsolete state-changing GET calls or misleading success animations.
        start = code.index("handle_system:function")
        end = code.index(",handle_user:function", start)
        if sha(code[start:end].encode()) != "90a7169ce39a6cd13eb3b2664f3fd9fdee0f22e60957e38c0bd9b90a57e0b5f6":
            raise ValueError("OEM maintenance menu anchor changed")
        code = code[:start] + 'handle_system:function(e,t){t.show=!1;if(e===0||e==="0")window.location.assign("/oem-tools/#reboot-check");else if(e===1||e==="1")window.location.assign("/oem-tools/#reset-check");else this.$router.push("/system/settings")}' + code[end:]
        app.write_text(code)
        # Fix the vendor dashboard's random suppression of high CPU usage,
        # disable overlapping polls, and preserve unknown samples as gaps.
        home = files / "www/assets/js/home.5db31f8c.js"
        dashboard = home.read_text()
        edits = (
            ('get_wifi5:function(){var t=this;this.$req.get("/webapi/webapi?op=getWiFi5").then((function(e){t.wifi5=e,console.log("wifi5g信息",e)}))}',
             'get_wifi5:function(){this.wifi5={supported:false,wifi5_enabled:"0"}}'),
            ('get_wifi5_guest:function(){var t=this;this.$req.get("/webapi?op=get_wifi_guest5").then((function(e){console.log("wifi5Guest",e),t.guest_info5=e}))}',
             'get_wifi5_guest:function(){this.guest_info5={supported:false,wifi5_enabled:"0"}}'),
            ('if(console.log("拓扑",r),console.log("wan",s),console.log("lan",o),e.topology=r,t&&t(r),e.wan_conf=s,e.lan_conf=o,a.cpu_usage>80){var u=Math.random(100);u<80&&(a.cpu_usage=Math.floor(a.cpu_usage/(1.5+Math.random())))}',
             'e.topology=r,t&&t(r),e.wan_conf=s,e.lan_conf=o;'),
            ('get_home_info:function(t){var e=this;this.$req.get',
             'get_home_info:function(t){var e=this;if(e._oemPolling)return;e._oemPolling=true;this.$req.get'),
            ('console.log("获取wifi2",e.wifi2),e.wifi5=c,console.log("获取wifi5",e.wifi5)}))}',
             'e.wifi5=c})).catch(function(){e.resp.device="";e.traffic={rx:"",tx:""};e.topology={port:[],internet:"unknown"};e.status4g="";e.apclient={};e.wifi2={};e.wifi5={supported:false,wifi5_enabled:"0"}}).finally(function(){e._oemPolling=false})}'),
            ('t.get_home_info()}),3e3)', 't.get_home_info()}),1e4)'),
            ('n=Number(t.traffic.tx),o=Number(t.traffic.rx)', 'n=t.traffic.tx===""||t.traffic.tx==null?null:Number(t.traffic.tx),o=t.traffic.rx===""||t.traffic.rx==null?null:Number(t.traffic.rx)'),
            ('if(e.cpu_usage>80){var i=Math.random(100);i<80&&(e.cpu_usage=Math.floor(e.cpu_usage/(1.5+Math.random())))}t.resp.device=e,console.log("系统信息",e)',
             't.resp.device=e'),
            ('console.log("shirt",i);',''),
        )
        for old,new in edits:
            if dashboard.count(old) != 1:
                raise ValueError("OEM dashboard patch anchor changed: " + old[:80])
            dashboard = dashboard.replace(old,new)
        wifi_observation_old = 'e.apclient=p,e.wifi2=l,e.wifi5=c'
        wifi_observation_new = 'e.apclient=p&&p.code==="1"?p:{},e.wifi2=l&&l.code==="1"?l:{},e.wifi5=c'
        if dashboard.count(wifi_observation_old)!=1:
            raise ValueError("OEM dashboard Wi-Fi observation anchor changed")
        dashboard=dashboard.replace(wifi_observation_old,wifi_observation_new)
        # Remove the disabled location dialog handler and its external map request.
        gps_start = dashboard.index("dialogGps:function()")
        gps_end = dashboard.index("format_value:function", gps_start)
        if sha(dashboard[gps_start:gps_end].encode()) != "4023ef753cc614deff1f7622d6cd309366a8eabd0df40c2e4292d0a5cf739bb4":
            raise ValueError("OEM GPS handler changed")
        gps_button = '1==t.$config.isGps?i("span",{on:{click:t.dialogGps}},[t._v("GPS")]):t._e()'
        if dashboard.count(gps_button) != 1:
            raise ValueError("OEM GPS button changed")
        dashboard = (dashboard[:gps_start] + dashboard[gps_end:]).replace(gps_button, "t._e()")
        home.write_text(dashboard)
        subprocess.run(["node","--check",str(home)],check=True)
        # Parse the redacted native log format without crashing on empty rows.
        log_page = files / "www/assets/js/chunk-2d0b2c80.76530190.js"
        log_code = log_page.read_text()
        old_log = r'''get_log:function(){var t=this;this.$req.get("/webapi?op=get_log_list").then((function(e){console.log(e);var i=e.data,s=i.split("\n"),n=[];s.forEach((function(t){var e={},i=t.split('"');e.content=i[1];var s=i[0].split(" ");e.date=s[0]+" "+s[1],e.type=s[2].substr(0,s[2].length-1),n.push(e)})),t.list=n}))}'''
        old_destroy = "beforeDestroy:function(){clearInterval(this.timer)}"
        if log_code.count(old_log) != 1 or log_code.count(old_destroy) != 1:
            raise ValueError("OEM system log method changed")
        log_method = (HERE / "frontend/system-log-method.js").read_text().strip()
        log_page.write_text(log_code.replace(old_log,log_method).replace(old_destroy,"beforeDestroy:function(){this._oemLogClosed=true;clearInterval(this.timer)}"))
        subprocess.run(["node","--check",str(log_page)],check=True)
        # Wire the original OEM connected-client action to the same native MAC
        # block list, with explicit confirmation and stale-revision protection.
        client = files / "www/assets/js/chunk-2d0c8fa4.ea2af3a8.js"
        client_code = client.read_text()
        old = 'operate:function(t){var e=this;console.log(t.operation);var i="REJECT"==t.operation?"ACCEPT":"REJECT";this.proxy_req("post","/webapi?op=set_wifi_client",{macaddr:t.macaddr,operation:i},(function(t){e.get_wifi_client()}),!0)}'
        new = 'operate:function(t){return this.applyClientPolicy(t)}'
        if client_code.count(old)!=1:
            raise ValueError("OEM client policy anchor changed")
        for anchor in ("get_wifi_client:function()", "operate:function(t)"):
            if client_code.count(anchor) != 1:
                raise ValueError("OEM client method anchor changed")
        first=client_code.index("get_wifi_client:function()")
        last=client_code.index("operate:function(t)",first)
        original_methods = client_code[first:last].replace("/cgi-bin/webapi?", "/webapi?")
        if sha(original_methods.encode()) != "d7b9dfbcdf75c32bb6983d59304293bc3e9e407b58afc803feee6f38016fdf7a":
            raise ValueError("OEM inventory read methods changed")
        methods = (HERE / "frontend/client-inventory-methods.js").read_text().strip()
        client_code = client_code[:first] + methods + "," + client_code[last:]
        replacements=(
            ('client_list:"",client_map:', 'client_list:[],client_status:"Wi-Fi inventory not checked",client_map:'),
            ('arp_list:"",arp_map:', 'arp_list:[],arp_status:"ARP inventory not checked",arp_map:'),
            ('i("page-loading"),"1"==t.client_show', 'i("page-loading"),i("p",{attrs:{role:"status"}},[t._v(t.client_status)]),"1"==t.client_show'),
            ('i("div",{staticClass:"table-title"},[t._v(" "+t._s(t.info2.title)+": ")])',
             'i("div",{staticClass:"table-title"},[t._v(" "+t._s(t.info2.title)+": ")]),i("p",{attrs:{role:"status"}},[t._v(t.arp_status)])'),
            ('created:function(){var t=this;this.get_wifi_client(),this.$bus.emit("changeTab",5),this.get_arp(),this.speed_timer=setInterval((function(){t.get_wifi_client(),t.get_arp()}),2e3)},activated:function(){var t=this;this.$bus.emit("changeTab",5),this.speed_timer=setInterval((function(){t.get_wifi_client(),t.get_arp()}),2e3)},deactivated:function(){clearInterval(this.speed_timer)},beforeDestroy:function(){clearInterval(this.speed_timer)}',
             'created:function(){this.$bus.emit("changeTab",5);this.startInventory()},activated:function(){this.$bus.emit("changeTab",5);this.startInventory()},deactivated:function(){this.stopInventory()},beforeDestroy:function(){this.stopInventory()}'))
        for before,after in replacements:
            if client_code.count(before)!=1:raise ValueError("OEM client inventory anchor changed")
            client_code=client_code.replace(before,after)
        client.write_text(client_code.replace(old,new))
        subprocess.run(["node","--check",str(client)],check=True)
        # Replace the vendor's state-changing GET calls with authenticated
        # POST, confirmation, and the current native network revision.
        wan = files / "www/assets/js/chunk-4f3e33ae.e79f6535.js"
        wan_code = wan.read_text()
        for op,action,label in (("pppoe_disconnect","DISCONNECT_ETHERNET_PPPOE","disconnect"),("pppoe_reconnect","RECONNECT_ETHERNET_PPPOE","reconnect")):
            old = 'this.proxy_req("get","/webapi?op='+op+'",{'+label+':"'+label+'"},(function('+("e" if label=="disconnect" else "t")+'){console.log('+("e,t._throttle" if label=="disconnect" else "t")+')}),!0)'
            new = 'var t=this;if(!window.confirm("'+label.capitalize()+' Ethernet WAN PPPoE?"))return;return this.$req.get("/webapi?op=get_pppoe_status").then(function(x){if(!x||x.code!=="1"||!/^[0-9a-f]{64}$/.test(x.revision||""))throw Error("PPPoE state unavailable");return t.$req.post("/webapi?op='+op+'",{revision:x.revision,confirmation:"'+action+'"})}).then(function(x){if(!x||x.code!=="1"||x.apply_state!=="pending_verification")throw Error("PPPoE request rejected");t.$message.success("Requested; check connection status.")}).catch(function(){t.$message.error("PPPoE request failed; refresh status.")})'
            if wan_code.count(old)!=1:
                raise ValueError("OEM PPPoE action anchor changed: "+op)
            wan_code=wan_code.replace(old,new)
        old=r'this.proxy_req("get","/webapi?op=pppoe_detection",{pppoe_detection:"pppoe_detection"},(function(e){console.log(e),t.detectionList=e.data.pppoe_detection.split("\n")}),!0)'
        new=r'if(!window.confirm("Discover Ethernet PPPoE access concentrators?"))return;t.detectionList=[];return this.$req.post("/webapi?op=pppoe_detection",{confirmation:"DISCOVER_ETHERNET_PPPOE"}).then(function(x){if(!x||x.code!=="1"||!x.data||!/^([0-9]|[1-9][0-9]|1[0-9][0-9]|2[0-4][0-9]|25[0-5])$/.test(x.data.exit_code)||typeof x.data.pppoe_detection!=="string"||x.data.pppoe_detection.length>2048)throw Error("Discovery unavailable");t.detectionList=["Exit code: "+x.data.exit_code].concat(x.data.pppoe_detection.split("\n"))}).catch(function(){t.$message.error("Ethernet discovery unavailable.")})'
        if wan_code.count(old)!=1:
            raise ValueError("OEM PPPoE discovery anchor changed")
        wan.write_text(wan_code.replace(old,new))
        subprocess.run(["node","--check",str(wan)],check=True)
        # Keep the original OEM forms; save against the revision actually shown
        # to the user, never fetch a newer revision just before overwriting it.
        def edit_chunk(name, edits):
            path = files / "www/assets/js" / name
            value = path.read_text()
            for old,new in edits:
                if value.count(old)!=1:
                    raise ValueError("OEM network form anchor changed: "+name+" "+old[:70])
                value=value.replace(old,new)
            path.write_text(value)
            subprocess.run(["node","--check",str(path)],check=True)
        # Both vendor Wi-Fi views embed the same legacy POST callback.
        # Bind only the exact reviewed method, preserving every other field.
        for name in ("chunk-6ddd92d1.596da49b.js","chunk-67c1125f.01200281.js"):
            path=files/"www/assets/js"/name
            code=path.read_text()
            if code.count("getOptions:function")!=1:raise ValueError("Wi-Fi regulatory method anchor changed")
            start=code.index("getOptions:function")
            end=code.index(",operate:function",start)
            regulatory_original=code[start:end]
            if sha(regulatory_original.replace("/cgi-bin/webapi?","/webapi?").encode())!="0a3cc0d2c756c4024f2e9ce789a53c6473e424a14ebe85f8ee399cbd5bfe96e6":
                raise ValueError("Wi-Fi regulatory callback changed")
            edit_chunk(name,[(regulatory_original,(HERE/"frontend/wifi-regulatory-method.js").read_text().strip())])
        diagnostics_name = 'chunk-2d0c4a94.805a5d25.js'
        diagnostic_js = (files / "www/assets/js" / diagnostics_name).read_text()
        begin = diagnostic_js.index("handle_submit:function")
        end = diagnostic_js.index("},created:function", begin)
        diagnostic_handler = diagnostic_js[begin:end]
        if hashlib.sha256(diagnostic_handler.encode()).hexdigest() != '752fbde0d6a52716ce76180f43e67602e5fa7907ee1feb2540f356474e841e21':
            raise ValueError("OEM diagnostics submit handler changed")
        cleanup = "function(){this._diagnosticRequest=null;this.log_info=[];}"
        edit_chunk(diagnostics_name, [
            (diagnostic_handler, (HERE / "frontend/diagnostics-method.js").read_text().strip()),
            ('label:"WGET"', 'label:"LTE HTTPS (fixed endpoint)"'),
            ("},created:function", "},deactivated:"+cleanup+",beforeDestroy:"+cleanup+",created:function"),
            ('l("os-entry",{attrs:{item:t.data.fields[0]}}', 't.selected.net_tool==="wget"?t._e():l("os-entry",{attrs:{item:t.data.fields[0]}}'),
            ('l("os-entry",{attrs:{item:t.data.fields[2]}}', 't.selected.net_tool==="wget"?t._e():l("os-entry",{attrs:{item:t.data.fields[2]}}'),
        ])
        survey_method = (HERE / "frontend/survey-method.js").read_text().strip()
        for name, digest in (
            ("chunk-2d0a421e.a9021053.js", "ac90c47e71e97bbf8fac54d05af16d599b06a95483759b977d604b41a9f7b805"),
            ("chunk-74ad2fa9.83e873d7.js", "88f9426af9f5bb68734d85129173b94fce8a4109cc6ef786e492616a6ca119ae"),
        ):
            stock = (files / "www/assets/js" / name).read_text()
            begin = stock.index("site_investigate:function")
            method = stock[begin:stock.index(",hexToStr:function", begin)]
            if sha(method.replace("/webapi/webapi?", "/webapi?").replace("/webapi/?", "/webapi?").encode()) != digest:
                raise ValueError("OEM survey method changed: " + name)
            edit_chunk(name, [(method, "site_investigate:" + survey_method)])
        # Replace the obsolete vendor power modes with the native dBm contract.
        power_name="chunk-2d0de517.2890033a.js"
        power_source=(files / "www/assets/js" / power_name).read_text()
        start=power_source.index("var s=function(){")
        end=power_source.index(',c=a,n=i("2877")',start)
        component=power_source[start:end]
        if sha(component.encode())!="bdadb7969bd23b8a461713aff8a7336a3efbf94ec46e5d1707806a9c1116b905":
            raise ValueError("OEM power component changed")
        edit_chunk(power_name, [(component,"var a="+(HERE / "frontend/power-view.js").read_text().strip()+",s=a.render,l=[]")])
        # Replace vendor global restart form with native LTE monitor interval.
        watchdog_name="chunk-cf453918.561907ef.js"
        watchdog_source=(files / "www/assets/js" / watchdog_name).read_text()
        start=watchdog_source.index("var i=function(){")
        end=watchdog_source.index(',s=r,c=n("2877")',start)
        component=watchdog_source[start:end]
        if sha(component.encode())!="34f54cd5c6c79acfa3a6c4e651d0d41df9161abd9e0540934abf474cda41774f":
            raise ValueError("OEM watchdog component changed")
        edit_chunk(watchdog_name, [(component,"var r="+(HERE / "frontend/watchdog-view.js").read_text().strip()+",i=r.render,o=[]")])
        # Keep unsupported timezone and NTP server-mode changes read-only.
        ntp_name="chunk-2d21dbcb.d508d1ac.js"
        ntp_source=(files / "www/assets/js" / ntp_name).read_text()
        a=ntp_source.index("var i=function()"); b=ntp_source.index(",a=o,c=",a)
        component=ntp_source[a:b]
        routed=component.replace('/webapi?','/cgi-bin/webapi?')
        if sha(routed.encode())!="b64ab846cc9257d8168c16541fa009af9ae969000133dab856f9f2685d5f0c86":
            raise ValueError("OEM NTP component changed")
        edit_chunk(ntp_name, [(component,"var o="+(HERE / "frontend/ntp-view.js").read_text().strip()+",i=o.render,s=[]")])
        # Only supported native defaults and software offload are editable.
        for name,start,end,digest,kind,prefix,suffix in (
            ("chunk-f69e95a2.1b05a45e.js","var i=function(){",",n=l,o=","bf2ef9f69273a7a4ec700d94b72ff22292170d2d134e470a80b0d5010a5685ed","defaults","var l=",",i=l.render,s=[]"),
            ("chunk-2d2266bc.9711a822.js","var n=function(){",",s=c,o=","f15e8303aaeb344cd85204ef4d74bc581567f51a80e121e9221a71f8ecc59af7","offload","var c=",",n=c.render,i=[]"),
        ):
            source=(files / "www/assets/js" / name).read_text()
            a=source.index(start); b=source.index(end,a); component=source[a:b]
            if sha(component.encode())!=digest: raise ValueError("OEM firewall component changed")
            edit_chunk(name, [(component,prefix+(HERE / "frontend/firewall-defaults-view.js").read_text().strip()+"("+json.dumps(kind)+")"+suffix)])
        # Native managed route editor; vendor metric form is incompatible.
        route_name="chunk-f4abe284.0366174d.js"
        route_source=(files / "www/assets/js" / route_name).read_text()
        start=route_source.index("var r=function()")
        end=route_source.index(",s=o,c=",start)
        component=route_source[start:end]
        if sha(component.encode())!="96bee17676b3deed982112e1322acde341737821eed5a6ac4e8e44d9311e31b0":
            raise ValueError("OEM route component changed")
        edit_chunk(route_name, [(component,"var o="+(HERE / "frontend/route-view.js").read_text().strip()+",r=o.render,a=[]")])
        # Retire legacy write actions while retaining their read-only screens.
        retired_actions = (
            ('chunk-054410f4.4ba087eb.js', 'set_disk:function()', '},created:function()', 0, 'ef4f24ae784de28098b197b0784e072cb4716f2240e821ec23d0ed0871d8b964', 'set_disk:function(){this.$message.warning("Disk inventory only. Removal is not available on this firmware.")}'),
            ('chunk-67a9aa7e.bc7a8d2d.js', 'setWan:function(t)', '}}}),c=o', 1, '7c2ff2d96397c724311a6f7fdb4dfbf4c4c4e1a4dee28e7b179de868283f0701', 'setWan:function(){this.$message.warning("Physical WAN/LAN port mapping is fixed on WE5927-2SIM.")},set_wan:function(){this.$message.warning("Physical port remapping is unavailable.")}'),
            ('chunk-35f2fde8.10293474.js', 'meshAction:function()', '},created:function()', 0, 'e50c1d925487f63136e92b942309eaaf2a3f11b71b29c92ab922600db049932d', 'meshAction:function(){this.$message.warning("Mesh provisioning is unavailable. Use the read-only mesh inventory in Native services.")}'),
        )
        for name, first, last, offset, digest, replacement in retired_actions:
            stock = (files / "www/assets/js" / name).read_text()
            start = stock.index(first)
            end = stock.index(last, start) + offset
            old = stock[start:end]
            if sha(old.encode()) != digest:
                raise ValueError("OEM retired action anchor changed: " + name)
            edit_chunk(name, [(old, replacement)])
        # Retire the incompatible topology graph, including its debug fixture
        # and graph-module telemetry. Preserve the original webpack export ID.
        mesh_name = "chunk-35f2fde8.10293474.js"
        mesh_stock = (files / "www/assets/js" / mesh_name).read_text()
        mesh_start = mesh_stock.index(",bae9:function(t,e,n){") + 1
        mesh_end = mesh_stock.index("},c6eb:function",mesh_start) + 1
        mesh_module = mesh_stock[mesh_start:mesh_end]
        if sha(mesh_module.encode()) != "a6fc7166a08a9f4d3bd4a240aef536596f779596432eb53bd4da638a506ac0f9":
            raise ValueError("OEM mesh module changed")
        edit_chunk(mesh_name, [(mesh_module,'bae9:function(t,e,n){"use strict";n.r(e);e["default"]='+(HERE/"frontend/mesh-view.js").read_text().strip()+'}')])
        # Native guarded DMZ and port-forwarding components; preserve webpack IDs.
        for name,start,end,extra,digest,head,kind in (
            ('chunk-2d0e1dcc.1a57598e.js', '"7bf1":function(t,e,s){', '}}]);', 1, '15fb9e201bd14b05fc39953746549a8fb9e3dfb66aeb588519c1df2c48b78fdf', '"7bf1":function(t,e,s){"use strict";s.r(e);e["default"]=', 'dmz'),
            ('chunk-34050672.a73844bb.js', '"81e9":function(e,t,a){', '},"9b7f":function', 1, '9324e346ae71dd211786a73d5f8668002c3eedbd4cd647595b5f119c8b331cef', '"81e9":function(e,t,a){"use strict";a.r(t);t["default"]=', 'forward'),
        ):
            stock=(files/"www/assets/js"/name).read_text()
            a=stock.index(start); b=stock.index(end,a)+extra
            component=stock[a:b]
            routed=component
            for legacy in ('"/webapi/webapi?', '"/webapi/?', '"/webapi?', "'/webapi/webapi?", "'/webapi/?", "'/webapi?"):
                routed=routed.replace(legacy, legacy[0]+"/cgi-bin/webapi?")
            if sha(routed.encode())!=digest: raise ValueError("OEM forwarding component changed: "+name)
            view=(HERE/"frontend/forwarding-view.js").read_text().strip()
            edit_chunk(name,[(component,head+view+"('"+kind+"')}")])
        # Use native revision and receipt-aware forwarding policy controls.
        ttl_name="chunk-2d0d091d.e25d2087.js"
        ttl_stock=(files/"www/assets/js"/ttl_name).read_text()
        ttl_start=ttl_stock.index("var l=function()")
        ttl_end=ttl_stock.index(',s=a,c=n("2877")',ttl_start)
        ttl_component=ttl_stock[ttl_start:ttl_end]
        if sha(ttl_component.encode())!="9185af83b432b62271c0f757d7fa3ceac05665bfc4628e44740d650bd981fc63":
            raise ValueError("OEM TTL component changed")
        edit_chunk(ttl_name,[(ttl_component,"var a="+(HERE/"frontend/ttl-view.js").read_text().strip()+",l=a.render,i=[]")])
        # Preserve native disk inventory only; reject stale/malformed replies.
        disk_name = "chunk-054410f4.4ba087eb.js"
        disk_old = (files / "www/assets/js" / disk_name).read_text()
        start = disk_old.index("var s=function()",disk_old.index("ceea:function"))
        end = disk_old.index(",n=c,a=",start)
        disk_component = disk_old[start:end]
        if sha(disk_component.encode()) != "b894e8cd46619015dec5abea4158b90a7aeff3d49b1e546658e1f1d25bc73614":
            raise ValueError("OEM disk component changed")
        edit_chunk(disk_name, [(disk_component,"var c="+(HERE/"frontend/disk-view.js").read_text().strip()+",s=c.render,d=[]")])
        # Retire both SMB edit components, including direct navigation.
        # Existing native inventory is the only supported service surface.
        smb_components = (
            ('chunk-33a47ebe.c8f6e7f1.js', '9b7917180a6d673224dc39d768ae02728d3c4baf57340997f1b291a694bcbdaf'),
            ('chunk-2d213e1f.23b815a9.js', '1d12924b6cdb52e97f76a83d06f55463286c93146d1e2be6c8302e27afe4ef32'),
        )
        for name, digest in smb_components:
            stock = (files / "www/assets/js" / name).read_text()
            marker = 'af26:function' if 'af26:function' in stock else '"af26":function'
            start = stock.index('var a=function()', stock.index(marker))
            end = stock.index(',l=n,o=e("2877")', start)
            component = stock[start:end]
            if sha(component.encode()) != digest:
                raise ValueError("OEM SMB component changed: " + name)
            view = (HERE / "frontend/smb-view.js").read_text().strip()
            edit_chunk(name, [(component, "var n=" + view + ",a=n.render,i=[]")])
        for name in ("chunk-74b534eb.83542645.js", "chunk-2d2213f8.4e8313da.js"):
            edit_chunk(name, [
                ('t.values=t.obj_to_arr(e,t.form_dict),console.log(t.values)',
                 't.values=t.obj_to_arr(e,t.form_dict)'),
                ('t.proto=this.category,console.log(t),this.proxy_req',
                 't.proto=this.category,this.proxy_req'),
            ])
        # Native optional services replace incompatible legacy edit forms.
        optional_components = (('chunk-2d20f743.9c6cf458.js', 'var s=function(){', ',r=l,c=o("2877")', '698a200e3dd2e42a544f861782f940a9fff32d5f6000b6de7014f3da37312100', 'sqm', 'var l=', ',s=l.render,n=[]'), ('chunk-2d224d12.c4bda38e.js', 'var o=function(){', ',l=i,a=s("2877")', '4b11c8e447f153a6cb09a0a0e37fc4264bd0b69b0d990046ab3542cb4ba1f9ad', 'ddns', 'var i=', ',o=i.render,n=[]'), ('chunk-2d225296.9ea3b9f6.js', 'var s=function(){', ',c=i,l=n("2877")', '8da7ae0a0b40e9a68f7517b3b1868ad1da7904a88ee221f2319537647d756046', 'openvpn', 'var i=', ',s=i.render,a=[]'))
        for name,first,last,digest,kind,prefix,suffix in optional_components:
            stock = (files / "www/assets/js" / name).read_text()
            start = stock.index(first)
            end = stock.index(last, start)
            component = stock[start:end]
            if sha(component.encode()) != digest:
                raise ValueError("OEM optional component changed: " + kind)
            view = (HERE / "frontend/optional-view.js").read_text().strip()
            edit_chunk(name, [(component, prefix + view + "(" + json.dumps(kind) + ")" + suffix)])
        # Stock backup used a public path and logged a base64 copy of the archive.
        # Keep its OEM menu entry and use the existing authenticated backup tools.
        backup_name = "chunk-153df413.d4aab695.js"
        stock = (files / "www/assets/js" / backup_name).read_text()
        start = stock.index("var i=function(){var e=this,t=e.$createElement")
        end = stock.index(',c=l,r=(a("0de8")', start)
        component = stock[start:end]
        if sha(component.encode()) != "fef7551e59956a1f824ad9cd561a5e66b22472c02e006529a6bff80bd4b57c9f":
            raise ValueError("OEM backup component changed")
        backup_view = (HERE / "frontend/backup-view.js").read_text().strip()
        edit_chunk(backup_name, [(component, "var i=" + backup_view +
            ',o=[],l={created:function(){this.$bus.emit("changeTab",1)}}')])
        firmware_name = "chunk-25db5b9c.30ea3a80.js"
        stock = (files / "www/assets/js" / firmware_name).read_text()
        start = stock.index("var a=function(){")
        end = stock.index(",d=u,r=", start)
        component = stock[start:end]
        if sha(component.encode()) != "eb8bc95737540869cfaf51d83f6be6cc0ef1a0880bd45b8eb19e3dbdc5b663a3":
            raise ValueError("OEM firmware component changed")
        firmware_view = (HERE / "frontend/firmware-view.js").read_text().strip()
        edit_chunk(firmware_name, [(component, "var u=" + firmware_view + ",a=u.render,n=[]")])
        # Guest remains optional; the legacy GET configuration form is retired.
        guest_name = "chunk-2d0c11c7.1bbced5d.js"
        stock = (files / "www/assets/js" / guest_name).read_text()
        start = stock.index("var i=function()")
        end = stock.index(',o=a,u=s("2877")', start)
        component = stock[start:end]
        if sha(component.encode()) != "5ac1c83f0c347983ba7200060fbb85444e673ac75f37133a1ed5a06d1ad7a8b8":
            raise ValueError("OEM guest component changed")
        guest_view = (HERE / "frontend/guest-view.js").read_text().strip()
        edit_chunk(guest_name, [(component, "var a=" + guest_view + ",i=a.render,n=[]")])
        voice_name = "chunk-2d0d6200.6fca3f4f.js"
        voice = (files / "www/assets/js" / voice_name).read_text()
        start = voice.index("var i=function")
        end = voice.index(",s=c,a=n(", start)
        original_component = voice[start:end]
        if sha(original_component.encode()) != "582fce02d37e159f71d6ce9458af04a7ea6de6b171b382cb9578ce520dbb89d7":
            raise ValueError("OEM voice component changed")
        edit_chunk(voice_name, [(original_component,
            'var i=function(){return this.$createElement("p","Voice service unavailable on this profile.")},o=[],c={}')])
        # Keep the shared polling helper and replace only the combined modem form.
        lte_components = (
            ("chunk-bcfb963a.0b89faf7.js", "a2db437951402ad88caa55b79bc121a45d35cb35e29881489e63b28bd211f1d7"),
            ("chunk-1ef12905.aa3de63a.js", "2cf349cc199983d070438865581739f205712962b3c79c0040c1d13114f3b47f"),
        )
        for name, digest in lte_components:
            source = (files / "www/assets/js" / name).read_text()
            start = source.index("var i=function(){")
            end = source.index(',r=o,l=(a("de9b"),a("2877"))', start)
            component = source[start:end]
            if sha(component.encode()) != digest:
                raise ValueError("OEM LTE component changed: " + name)
            view = (HERE / "frontend/lte-view.js").read_text().strip()
            poll = (HERE / "frontend/lte-poll-methods.js").read_text().strip()
            if view.count("/*__LTE_POLL_METHODS__*/") != 1:
                raise ValueError("LTE polling anchor missing")
            view = view.replace("/*__LTE_POLL_METHODS__*/", poll + ",")
            edit_chunk(name, [(component, "var o=" + view + ",i=o.render,n=[]")])
        name = "chunk-2d0b2983.5d159001.js"
        source = (files / "www/assets/js" / name).read_text()
        start = source.index(',t("os-input",{attrs:{item:e.origin.set_imei}')
        end = source.index("],1)},s=[]", start)
        method = source.index("setImei:function()")
        next_method = source.index("getPollingState:function(", method)
        edit_chunk(name, [
            (source[start:end], ''),
            (source[method:next_method], ''),
            (',set_imei:""', ''),
            ('console.log(t),i.imei=t.imei,e||(i.set_imei=t.imei)', 'i.imei=t.imei'),
            ('beforeDestroyed:function()', 'beforeDestroy:function()'),
        ])
        imei_source=(files / "www/assets/js" / name).read_text()
        start=imei_source.index("getImeiState:function(")
        end=imei_source.index("},created:function()",start)
        edit_chunk(name, [(imei_source[start:end], (HERE / "frontend/imei-read-method.js").read_text().strip()),
            ('created:function(){this.getImeiState(),this.timer=setInterval(this.getPollingState,2e3)},beforeDestroy:function(){clearInterval(this.timer)}',
             'created:function(){this.startIdentityPolling()},activated:function(){this.startIdentityPolling()},deactivated:function(){this.stopIdentityPolling()},beforeDestroy:function(){this.stopIdentityPolling()}')])
        lan_name="chunk-2d22c110.8a7728fb.js"
        lan_source=(files / "www/assets/js" / lan_name).read_text()
        lan_start=lan_source.index("set_lan_config:function()")
        lan_end=lan_source.index(",created:function()",lan_start)
        edit_chunk(lan_name, (
            ('get_lan_config:function(){var t=this;this.$req.get','get_lan_config:function(){var t=this;return this.$req.get'),
            ('var s=a.data;t.ipaddr=s.ipaddr,t.netmask=s.netmask,t.lan_config=a.data',
             'if(!a||a.code!=="1"||!a.data)throw Error("LAN unavailable");t._lanRevision=a.revision;var s=a.data;t.ipaddr=s.ipaddr,t.netmask=s.netmask,t.lan_config=a.data'),
            (lan_source[lan_start:lan_end],
             'set_lan_config:function(){var t=this;if(t._lanBusy||!t.isValidIP(t.ipaddr,t.netmask)||!/^[0-9a-f]{64}$/.test(t._lanRevision||""))return;if(!window.confirm("Save LAN configuration for next manual activation? Record the new IP address."))return;t._lanBusy=true;var a={ipaddr:t.ipaddr,netmask:t.netmask,revision:t._lanRevision,confirmation:"SAVE_NETWORK"};t._lanRevision="";t.$req.post("/webapi?op=set_lan_config",a).then(function(r){if(!r||r.code!=="1")throw Error("Save rejected");t.$message.success("Saved for next manual activation; no redirect or automatic restart.");return t.get_lan_config()}).catch(function(){t.$message.error("LAN save not confirmed; refresh configuration.")}).finally(function(){t._lanBusy=false})}}'),
            ('this.timer=setInterval(this.get_lan_config,3e3)','this.timer=setInterval(this.get_lan_status,3e3)'),
        ))
        lan_source=(files / "www/assets/js" / lan_name).read_text()
        start=lan_source.index("get_lan_config:function()")
        end=lan_source.index("get_lan_status:function()",start)
        edit_chunk(lan_name, [(lan_source[start:end],
            (HERE / "frontend/lan-read-method.js").read_text().strip()+","),
            ("deactivated:function(){clearInterval(this.timer)}","deactivated:function(){clearInterval(this.timer),this.invalidateLanRead()}"),
            ("beforeDestroy:function(){clearInterval(this.timer)}","beforeDestroy:function(){clearInterval(this.timer),this.invalidateLanRead()}"),
            ('activated:function(){this.$bus.emit("changeTab",2),this.timer=setInterval(this.get_lan_status,3e3)}',
             'activated:function(){this.$bus.emit("changeTab",2),this.get_lan_config(),this.timer=setInterval(this.get_lan_status,3e3)}')])
        wan_name="chunk-4f3e33ae.e79f6535.js"
        wan_source=(files / "www/assets/js" / wan_name).read_text()
        wan_start=wan_source.index("handleSave:function()")
        wan_end=wan_source.index(",create_pppoe_interval:function()",wan_start)
        edit_chunk(wan_name, (
            ('var i=e.data;console.log(e.data),t.selected_protocol=i.proto',
             'if(!e||e.code!=="1"||!e.data)throw Error("WAN unavailable");t._wanRevision=e.revision;var i=e.data;t._wanOriginalProto=i.proto;t.selected_protocol=i.proto'),
            (wan_source[wan_start:wan_end],
             'handleSave:function(){var t=this;if(t._wanBusy||!/^[0-9a-f]{64}$/.test(t._wanRevision||""))return;var p=t.selected_protocol;if(p!=="dhcp"&&p!=="static"){t.$message.error("Use the PPPoE profile editor in OEM tools. Existing credentials are not displayed.");return}var replacing=t._wanOriginalProto==="pppoe";var a={proto:p,revision:t._wanRevision,confirmation:replacing?"REPLACE_PPPOE_NEXT_BOOT":"SAVE_NETWORK"};if(p==="static"){Object.assign(a,{ipaddr:t.value_static[0],netmask:t.value_static[1],gateway:t.value_static[2],dns_primary:t.value_static[3]||"",dns_secondary:t.value_static[4]||""})}else Object.assign(a,{dns_primary:t.value_dhcp[0]||"",dns_secondary:t.value_dhcp[1]||""});if(!window.confirm(replacing?"Replace PPPoE with "+p+" at next manual activation? Existing PPPoE profile settings will be removed.":"Save Ethernet WAN configuration for next manual activation?"))return;t._wanBusy=true;t._wanRevision="";var epoch=t._wanEpoch||0;return t.$req.post("/webapi?op=set_wan_config",a).then(function(r){if(!r||r.code!=="1"||r.apply_state!=="pending_manual_activation")throw Error("Save rejected");if((t._wanEpoch||0)!==epoch)return false;return t.get_wan_config()}).then(function(ok){if((t._wanEpoch||0)!==epoch)return;if(ok!==true||t._wanOriginalProto!==p||!t.wan_config||t.wan_config.dns_primary!==a.dns_primary||t.wan_config.dns_secondary!==a.dns_secondary)throw Error("WAN readback unconfirmed");if(p==="static"){var mask=function(m){if(/^(?:[1-9]|[12][0-9]|30)$/.test(m))return Number(m);var parts=String(m).split(".");if(parts.length!==4||parts.some(function(x){return !/^(0|[1-9][0-9]?[0-9]?)$/.test(x)||Number(x)>255}))return -1;var v=parts.reduce(function(n,x){return n*256+Number(x)},0);for(var i=1;i<=30;i++)if(v===4294967296-Math.pow(2,32-i))return i;return -1};if(t.wan_config.ipaddr!==a.ipaddr||t.wan_config.gateway!==a.gateway||mask(a.netmask)<1||mask(t.wan_config.netmask)!==mask(a.netmask))throw Error("WAN static readback unconfirmed")};t.$message.success("Saved for next manual activation; verify connection manually.")}).catch(function(){if((t._wanEpoch||0)===epoch){t._wanRevision="";t.$message.error("WAN save not confirmed; refresh. Use native DNS settings for DNS changes.")}}).finally(function(){t._wanBusy=false})}'),
        ))
        wan_source=(files / "www/assets/js" / wan_name).read_text()
        start=wan_source.index("get_wan_config:function()")
        end=wan_source.index("get_wan_status:function()",start)
        edit_chunk(wan_name, [(wan_source[start:end],
            (HERE / "frontend/wan-read-method.js").read_text().strip()+","),
            ('this.traffic_timer=setInterval((function(){t.get_wan_config()}),3e3)',
             'clearInterval(this.traffic_timer),this.get_wan_config(),this.traffic_timer=setInterval((function(){t.get_wan_status()}),3e3)'),
            ('deactivated:function(){clearInterval(this.traffic_timer)}',
             'deactivated:function(){clearInterval(this.traffic_timer),this.invalidateWanRead()}'),
            ('beforeDestroy:function(){clearInterval(this.traffic_timer),clearInterval(this.pppoe_timer),console.log("distroyed")}',
             'beforeDestroy:function(){clearInterval(this.traffic_timer),clearInterval(this.pppoe_timer),this.invalidateWanRead()}')])
        # Both interface views use the same bounded, fail-closed observation.
        for iface,name,end_method in (("lan",lan_name,"set_lan_config:function()"),("wan",wan_name,"handleSave:function()")):
            source=(files / "www/assets/js" / name).read_text()
            start=source.index("get_"+iface+"_status:function()")
            end=source.index(end_method,start)
            methods=(HERE / "frontend/interface-status-methods.js").read_text().strip().replace("__IFACE__",iface)
            edit_chunk(name,[(source[start:end],methods+",")])
        edit_chunk(lan_name,[
            ('t[0]=this.$t("home.protoMap")[this.lan_status.proto],t[1]=this.lan_status.ipaddr,t[2]=this.lan_status.macaddr,t[3]=this.formatValue(this.formatByte(this.lan_status.tx)),t[4]=this.formatValue(this.formatByte(this.lan_status.rx)),t[5]=this.lan_status.txall,t[6]=this.lan_status.rxall,t[7]=this.formatDuration(this.lan_status.uptime)',
             't[0]=this.$t("home.protoMap")[this.lan_status.proto]||"--",t[1]=this.lan_status.ipaddr||"--",t[2]=this.lan_status.macaddr||"--",t[3]=this.observedStatusValue(this.lan_status.tx),t[4]=this.observedStatusValue(this.lan_status.rx),t[5]=this.observedStatusValue(this.lan_status.txall),t[6]=this.observedStatusValue(this.lan_status.rxall),t[7]=this.observedStatusValue(this.lan_status.uptime,"duration")'),
            ("deactivated:function(){clearInterval(this.timer),this.invalidateLanRead()}","deactivated:function(){clearInterval(this.timer),this.invalidateLanRead(),this.invalidateInterfaceStatus()}"),
            ("beforeDestroy:function(){clearInterval(this.timer),this.invalidateLanRead()}","beforeDestroy:function(){clearInterval(this.timer),this.invalidateLanRead(),this.invalidateInterfaceStatus()}")])
        edit_chunk(wan_name,[
            ('e[3]=this.formatByte(i.tx),e[4]=this.formatByte(i.rx),e[5]=this.formatByte(i.txall),e[6]=this.formatByte(i.rxall),e[7]=this.formatDuration(i.uptime)',
             'e[3]=this.observedStatusValue(i.tx),e[4]=this.observedStatusValue(i.rx),e[5]=this.observedStatusValue(i.txall),e[6]=this.observedStatusValue(i.rxall),e[7]=this.observedStatusValue(i.uptime,"duration")'),
            ("deactivated:function(){clearInterval(this.traffic_timer),this.invalidateWanRead()}","deactivated:function(){clearInterval(this.traffic_timer),this.invalidateWanRead(),this.invalidateInterfaceStatus()}"),
            ('beforeDestroy:function(){clearInterval(this.traffic_timer),clearInterval(this.pppoe_timer),this.invalidateWanRead()}','beforeDestroy:function(){clearInterval(this.traffic_timer),clearInterval(this.pppoe_timer),this.invalidateWanRead(),this.invalidateInterfaceStatus()}')])
        # Replace unused legacy binary status polling with a visible, native
        # observation that never equates Ethernet session state with internet.
        wan_source=(files / "www/assets/js" / wan_name).read_text()
        pppoe_start=wan_source.index("create_pppoe_interval:function()")
        pppoe_end=wan_source.index(",pppoe_click0:",pppoe_start)
        edit_chunk(wan_name, [
            (wan_source[pppoe_start:pppoe_end],(HERE/"frontend/pppoe-status-methods.js").read_text().strip()),
            ('pppoe_status:"",pppoe_timer:null','pppoe_status:"Not checked",pppoe_observed_ip:"",pppoe_busy:false,pppoe_timer:null'),
            ('i("os-loading",{ref:"os_load"','i("div",{directives:[{name:"show",rawName:"v-show",value:"pppoe"===t.selected_protocol,expression:"isPPPoE"}]},[i("p",{attrs:{role:"status"}},[t._v("Ethernet PPPoE: "+t.pppoe_status+(t.pppoe_observed_ip?" | IPv4: "+t.pppoe_observed_ip:"")+" | Internet not verified")]),i("button",{attrs:{type:"button",disabled:t.pppoe_busy},on:{click:t.refreshPppoeStatus}},[t._v(t.pppoe_busy?"Checking...":"Refresh PPPoE status")])]),i("os-loading",{ref:"os_load"'),
            ("deactivated:function(){clearInterval(this.traffic_timer),this.invalidateWanRead(),this.invalidateInterfaceStatus()}","deactivated:function(){clearInterval(this.traffic_timer),this.invalidateWanRead(),this.invalidateInterfaceStatus(),this.invalidatePppoeStatus()}"),
            ("beforeDestroy:function(){clearInterval(this.traffic_timer),clearInterval(this.pppoe_timer),this.invalidateWanRead(),this.invalidateInterfaceStatus()}","beforeDestroy:function(){clearInterval(this.traffic_timer),clearInterval(this.pppoe_timer),this.invalidateWanRead(),this.invalidateInterfaceStatus(),this.invalidatePppoeStatus()}")])
        dhcp_name="chunk-003dfc75.536cfc93.js"
        edit_chunk(dhcp_name, (
            ('get_dhcp_config:function(){var t=this;this.$req.get','get_dhcp_config:function(){var t=this;return this.$req.get'),
            ('get_static_dhcp:function(){var t=this;this.$req.get','get_static_dhcp:function(){var t=this;return this.$req.get'),
            ('console.log(e.data),t.prefix=e.data.dhcp_head','if(!e||e.code!=="1"||!e.data)throw Error("DHCP unavailable");t._dhcpRevision=e.revision;t.prefix=e.data.dhcp_head'),
            ('var a=parseInt(e.data.dhcp_lease),i=Math.floor(a/3600),s=Math.floor(a/60%60);i>0?(t.$set(t.dhcp_state,3,i),t.$set(t.dhcp_state,4,"h")):(t.$set(t.dhcp_state,3,s),t.$set(t.dhcp_state,4,"m"))',
             'var m=/^([0-9]+)([smhd]?)$/.exec(String(e.data.dhcp_lease));if(!m)throw Error("Unsupported lease format");var a=Number(m[1])*({"":1,s:1,m:60,h:3600,d:86400}[m[2]]);if(a%60!==0)throw Error("Lease not a whole minute");a%3600===0?(t.$set(t.dhcp_state,3,a/3600),t.$set(t.dhcp_state,4,"h")):(t.$set(t.dhcp_state,3,a/60),t.$set(t.dhcp_state,4,"m"))'),
            ('this.proxy_req("get","/webapi?op=set_dhcp_config",s,(function(t){"1"==t.code&&e.get_dhcp_config()}),!0,this.$t("network.dhcp.resultMap"))',
             'if(e._dhcpBusy||!/^[0-9a-f]{64}$/.test(e._dhcpRevision||"")||!window.confirm("Apply DHCP pool settings? Client service may briefly restart."))return;e._dhcpBusy=true;Object.assign(s,{revision:e._dhcpRevision,confirmation:"SAVE_DHCP_POOL"});e._dhcpRevision="";e.$req.post("/webapi?op=set_dhcp_config",s).then(function(r){if(!r||r.code!=="1")throw Error("DHCP rejected");return e.get_dhcp_config()}).catch(function(){e.$message.error("DHCP save not confirmed; refresh.")}).finally(function(){e._dhcpBusy=false})'),
            ('"SL"==t.corporation&&e.arp_mac_list.forEach','if(!e||e.code!=="1"||!Array.isArray(e.data))throw Error("Reservation list unavailable");t._reservationRevision=e.revision;"SL"==t.corporation&&e.arp_mac_list.forEach'),
            ('console.log(e),this.proxy_req("post","/webapi?op=delete_static_dhcp",e,(function(t){"1"==t.code&&a.get_static_dhcp()}),!0)',
             'if(e.maclist.length!==1){a.$message.error("Select one reservation at a time.");return}if(!/^[0-9a-f]{64}$/.test(a._reservationRevision||"")){a.$message.error("Refresh reservation list.");return}window.confirm("Delete selected DHCP reservation?")&&(e.revision=a._reservationRevision,e.confirmation="DELETE_RESERVATION",a._reservationRevision="",a.$req.post("/webapi?op=delete_static_dhcp",e).then(function(r){if(!r||r.code!=="1")throw Error("Delete rejected");return a.get_static_dhcp()}).catch(function(){a.$message.error("Delete not confirmed; refresh. Select one reservation at a time.")}))'),
        ))
        # Preserve the vendor form, replace its reservation transaction methods.
        dhcp_source=(files / "www/assets/js" / dhcp_name).read_text()
        start=dhcp_source.index("put_static:function()")
        end=dhcp_source.index("get_dhcp_config:function()",start)
        edit_chunk(dhcp_name, [(dhcp_source[start:end],
            (HERE / "frontend/dhcp-reservation-methods.js").read_text().strip()+",")])
        # Active leases must never remain visible after failed or late polls.
        dhcp_source=(files / "www/assets/js" / dhcp_name).read_text()
        start=dhcp_source.index("get_dhcp_allocation:function()")
        end=dhcp_source.index("switch_dhcp:function()",start)
        edit_chunk(dhcp_name, [(dhcp_source[start:end],
            (HERE / "frontend/dhcp-lease-method.js").read_text().strip()+","),
            ("deactivated:function(){clearInterval(this.timer),this.timer=null}",
             "deactivated:function(){clearInterval(this.timer),this.timer=null,this.invalidateLeaseRead()}"),
            ("beforeDestroy:function(){clearInterval(this.timer),this.timer=null}",
             "beforeDestroy:function(){clearInterval(this.timer),this.timer=null,this.invalidateLeaseRead()}")])
        edit_chunk(dhcp_name, [
            ('dhcp_allocation:[],timer:null','dhcp_allocation:[],leaseState:"unavailable",timer:null'),
            ('t._v(" "+t._s(t.info1.title)+": ")',
             't._v(" "+t._s(t.info1.title)+": "+({loading:"Refreshing",observed:"Observed leases",empty:"No active leases",unavailable:"Lease data unavailable"}[t.leaseState]||"Lease data unavailable"))')])
        dhcp_source=(files / "www/assets/js" / dhcp_name).read_text()
        start=dhcp_source.index("get_dhcp_config:function()")
        end=dhcp_source.index("get_dhcp_allocation:function()",start)
        save=dhcp_source.index("set_dhcp_config:function()")
        stop=dhcp_source.index("batch_confirm:function()",save)
        edit_chunk(dhcp_name, [
            (dhcp_source[start:end],(HERE / "frontend/dhcp-pool-methods.js").read_text().strip()+","),
            (dhcp_source[save:stop],(HERE / "frontend/dhcp-pool-save.js").read_text().strip()+","),
            ("deactivated:function(){clearInterval(this.timer),this.timer=null,this.invalidateLeaseRead()}","deactivated:function(){clearInterval(this.timer),this.timer=null,this.invalidateLeaseRead(),this.invalidateDhcpConfig()}"),
            ("beforeDestroy:function(){clearInterval(this.timer),this.timer=null,this.invalidateLeaseRead()}","beforeDestroy:function(){clearInterval(this.timer),this.timer=null,this.invalidateLeaseRead(),this.invalidateDhcpConfig()}"),
            ('activated:function(){var t=this;this.timer=setInterval((function(){t.get_dhcp_allocation()}),3e3)}','activated:function(){var t=this;this.get_dhcp_config(),this.timer=setInterval((function(){t.get_dhcp_allocation()}),3e3)}')])
        # Replace the legacy seven-day chart with the actual volatile native
        # 24-hour observation contract, preserving the original navigation.
        traffic_name = "chunk-2d0dac93.ea499f5a.js"
        traffic = (files / "www/assets/js" / traffic_name).read_text()
        start = traffic.index("var n=function(){")
        end = traffic.index(",m=Object(c[", start)
        old = traffic[start:end]
        if sha(old.encode()) != "82bf7c13f0cdff7a476d635a1b519c363bd694f16324d0d5d6f4c34e178ce769":
            raise ValueError("OEM traffic component changed")
        view = (HERE / "frontend/traffic-view.js").read_text().strip()
        edit_chunk(traffic_name, [(old, "var p=" + view + ',n=p.render,e=[],c=a("2877")')])
        # Use native revision and numeric weekday contract for schedule edits.
        cron_name = "chunk-2d228ff9.2e04f036.js"
        cron = (files / "www/assets/js" / cron_name).read_text()
        start = cron.index("var i=function(){")
        end = cron.index(",l=Object(c[", start)
        old = cron[start:end]
        if sha(old.encode()) != "fa013efcc06de2a31116df06adf3f84e047593e2f8b65a54b26b8f8dc85025c5":
            raise ValueError("OEM schedule component changed")
        view = (HERE / "frontend/schedule-view.js").read_text().strip()
        edit_chunk(cron_name, [(old, "var s=" + view + ',i=s.render,n=[],c=a("2877")')])
        routed = route_oem_cgi(files / "www")
        if routed < 100:
            raise ValueError("incomplete OEM CGI route inventory")
        code = app.read_text()
        # JS syntax validation is mandatory at staging.
        subprocess.run(["node", "--check", str(app)], check=True)
        cgi = files / "www/cgi-bin/webapi"
        cgi.parent.mkdir()
        shutil.copyfile(HERE / "backend/webapi", cgi)
        cgi.chmod(0o755)
        adapter = files / "usr/libexec/oem-updated/read-only-adapter"
        adapter.parent.mkdir(parents=True)
        shutil.copyfile(HERE / "backend/read-only-adapter.sh", adapter)
        adapter.chmod(0o755)
        writer = adapter.parent / "write-adapter"
        shutil.copyfile(HERE / "backend/write-adapter.sh", writer)
        writer.chmod(0o755)
        diagnostics = adapter.parent / "diagnostics-adapter"
        shutil.copyfile(HERE / "backend/diagnostics-adapter.sh", diagnostics)
        diagnostics.chmod(0o755)
        home_adapter = adapter.parent / "home-adapter"
        shutil.copyfile(HERE / "backend/home-adapter.sh", home_adapter)
        home_adapter.chmod(0o755)
        backup = adapter.parent / "shared-backup"
        shutil.copyfile(HERE.parent / "veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-backup", backup)
        backup.chmod(0o755)
        shared = HERE.parent / "veci-v2/packages/veci-v2-ui/files/www"
        # Reuse native controls, not the complete VeCI frontend or a second backend.
        tools = files / "www/oem-tools"
        tools.mkdir()
        for name in ("sms-codec.js", "sms-center.js", "backup.js", "dns-settings.js", "guest-check.js", "uplink.js"):
            shutil.copyfile(shared / "veci2" / name, tools / name)
        # SMS UI is now canonical; do not fork or rewrite the shared module.
        if (tools / "sms-center.js").read_bytes() != (shared / "veci2/sms-center.js").read_bytes():
            raise ValueError("SMS frontend source divergence")
        for name in ("tools.js", "tools.css", "wifi-observation.js"):
            shutil.copyfile(HERE / "frontend" / name, tools / name)
        # Extract only the reviewed panels and keep the OEM root landing intact.
        native_html = (shared / "veci2/index.html").read_text()
        def panel(marker):
            start = native_html.index(marker)
            begin = native_html.rindex("<article ", 0, start)
            end = native_html.index("</article>", start) + len("</article>")
            return native_html[begin:end]
        sms_panel = panel('id="sms-status"')
        backup_panel = panel('id="backup-export"')
        dns_panel = panel('id="dns-form"')
        guest_panel = panel('id="guest-status-read"')
        uplink_panel = panel('id="uplink-refresh"')
        (tools / "index.html").write_text(
            '<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>OEM Updated — Services</title><link rel="stylesheet" href="tools.css"><body>'
            '<header><h1>OEM Updated — Services</h1><a href="/">Kembali ke OEM</a></header>'
            '<form id="login"><h2>Login router</h2><p>Login ulang untuk kontrol privat.</p>'
            '<label>Username<input id="username" autocomplete="username" required></label>'
            '<label>Password<input id="password" type="password" autocomplete="current-password" required></label>'
            '<button id="login-button">Login</button><p id="login-result" role="status"></p></form>'
            '<main id="tools" hidden><button id="logout">Logout</button>'
            '<button id="sms-refresh">Refresh SMS status</button><button id="dns-refresh">Refresh DNS</button>'
            + sms_panel + dns_panel +
            '<article><h2>DHCP LAN</h2><p>Rentang menggunakan offset alamat dari subnet LAN, akhir eksklusif.</p>'
            '<button id="dhcp-refresh" type="button">Baca konfigurasi</button><form id="dhcp-form">'
            '<label>DHCP<select id="dhcp-enabled"><option value="1">Aktif</option><option value="0">Nonaktif</option></select></label>'
            '<label>Offset awal<input id="dhcp-start" type="number" min="1" max="99999" required></label>'
            '<label>Offset akhir eksklusif<input id="dhcp-end" type="number" min="2" max="99999" required></label>'
            '<label>Masa sewa<input id="dhcp-lease" maxlength="12" placeholder="12h" required></label>'
            '<button id="dhcp-save" disabled>Simpan dan terapkan</button></form><p id="dhcp-result" role="status"></p></article>'
            '<article><h2>Traffic lokal — 24 jam terakhir</h2><p>Hanya interval yang terukur, data di RAM; reset saat reboot. Bukan kuota operator.</p>'
            '<button id="traffic-refresh" type="button">Baca traffic terukur</button><pre id="traffic-result" class="result" role="status"></pre>'
            '<button id="internet-check" type="button">Uji koneksi internet LTE</button><p id="internet-result" role="status"></p></article>'
            + guest_panel +
            '<article><h2>Captive portal guest (addon opsional)</h2><p>Kontrol profil captive portal existing saja, terpisah dari Guest WPA2 native.</p>'
            '<button id="guest-refresh" type="button">Baca status</button>'
            '<button id="guest-enable" type="button" disabled>Aktifkan saat boot berikutnya</button>'
            '<button id="guest-disable" type="button" disabled>Nonaktifkan saat boot berikutnya</button>'
            '<p id="guest-result" role="status"></p></article>'
            '<article><h2>Firewall &amp; NAT</h2><p>WAN management remains blocked. Software offload only.</p>'
            '<button id="fw-refresh" type="button">Baca konfigurasi</button>'
            '<form id="fw-form"><label><input id="fw-drop" type="checkbox">Drop invalid packets</label>'
            '<label><input id="fw-syn" type="checkbox">SYN flood protection</label>'
            '<button id="fw-save" disabled>Simpan firewall</button></form>'
            '<form id="offload-form"><label><input id="fw-offload" type="checkbox">Software flow offload</label>'
            '<button id="offload-save" disabled>Simpan NAT offload</button></form>'
            '<p id="fw-result" role="status"></p></article>'
            '<article><h2>MAC access control (LAN to WAN)</h2><p>Blocks forwarded LAN traffic to WAN; router management remains available. Software offload is disabled when a block list is configured.</p>'
            '<button id="mac-refresh" type="button">Baca daftar</button><form id="mac-form">'
            '<label>MAC address, satu per baris<textarea id="mac-list" rows="5" maxlength="288"></textarea></label>'
            '<button id="mac-save" disabled>Simpan daftar</button></form><p id="mac-result" role="status"></p></article>'
            '<article><h2>Observasi Wi-Fi 2.4 GHz</h2><p>Jumlah station dari iw dan hostapd, bukan uji konektivitas client.</p>'
            '<button id="wifi-observation-refresh" type="button">Baca observasi</button>'
            '<pre id="wifi-observation-result" role="status"></pre></article>'
            '<article><h2>Wi-Fi transmit power</h2><p>Power dBm, or auto. Manual setting must be within the current regulatory limit. No live radio restart.</p>'
            '<button id="power-refresh" type="button">Baca power</button><form id="power-form">'
            '<label>Power (auto atau dBm)<input id="power-value" required maxlength="4"></label>'
            '<button id="power-save" disabled>Simpan untuk boot berikutnya</button></form><p id="power-result" role="status"></p></article>'
            '<article><h2>Scheduled reboot (optional)</h2><p>Disabled by default. Enabling this schedule will interrupt connections at the selected time.</p>'
            '<button id="schedule-refresh" type="button">Baca jadwal</button><form id="schedule-form">'
            '<label><input id="schedule-enabled" type="checkbox">Enable scheduled reboot</label>'
            '<label>Hour<input id="schedule-hour" type="number" min="0" max="23" required></label>'
            '<label>Minute<input id="schedule-minute" type="number" min="0" max="59" required></label>'
            '<label>Days (0 Sunday to 6 Saturday, comma separated)<input id="schedule-days" required maxlength="13"></label>'
            '<button id="schedule-save" disabled>Simpan jadwal</button></form><p id="schedule-result" role="status"></p></article>'
            '<article><h2>Optional services: DDNS / SQM</h2><p>Requires an installed compatible addon. SQM profiles can be created disabled; DDNS requires an existing profile. Settings are saved for next boot; no automatic restart. SQM requires offload disabled.</p>'
            '<button id="optional-refresh" type="button">Baca status addon</button>'
            '<p id="ddns-result" role="status"></p><button id="ddns-toggle" disabled>Toggle DDNS</button>'
            '<button id="ddns-check" disabled>Check DNS lookup</button><pre id="ddns-lookup-result" class="result"></pre>'
            '<p id="sqm-result" role="status"></p><button id="sqm-toggle" disabled>Toggle SQM</button>'
            '<form id="sqm-form"><label>Interface<select id="sqm-interface"><option>usb0</option><option>eth0.2</option><option>pppoe-wan</option></select></label>'
            '<label>Download (kbit/s)<input id="sqm-download" type="number" min="64" max="2000000" required></label>'
            '<label>Upload (kbit/s)<input id="sqm-upload" type="number" min="64" max="2000000" required></label>'
            '<label>Queue<select id="sqm-queue"><option value="cake:piece_of_cake.qos">CAKE simple</option><option value="cake:layer_cake.qos">CAKE layered</option><option value="fq_codel:simple.qos">FQ-CoDel</option></select></label>'
            '<button id="sqm-save" disabled>Save disabled profile</button></form></article>'
            '<article><h2>IPv4 forwarding TTL (optional)</h2><p>Default disabled. Scope: LAN to WAN forwarding only, not locally originated traffic. Flow offload must be disabled.</p>'
            '<button id="ttl-refresh" type="button">Baca TTL</button><form id="ttl-form">'
            '<label><input id="ttl-enabled" type="checkbox">Enable forwarding TTL policy</label>'
            '<label>TTL (1–255)<input id="ttl-value" type="number" min="1" max="255"></label>'
            '<button id="ttl-save" disabled>Simpan TTL</button></form><p id="ttl-result" role="status"></p></article>'
            '<article><h2>Ethernet PPPoE profile</h2><p>Save for next manual activation. LTE settings are preserved. Credentials are never returned to the browser.</p>'
            '<button id="pppoe-refresh" type="button">Baca status PPPoE</button><form id="pppoe-profile" autocomplete="off">'
            '<label>Account<input id="pppoe-account" maxlength="128" required autocomplete="off"></label>'
            '<label>Password<input id="pppoe-secret" type="password" maxlength="128" required autocomplete="new-password"></label>'
            '<label>Service (optional)<input id="pppoe-service" maxlength="64"></label>'
            '<label>Access concentrator (optional)<input id="pppoe-ac" maxlength="64"></label>'
            '<button id="pppoe-save" disabled>Save PPPoE profile</button></form><p id="pppoe-result" role="status"></p></article>'
            '<article><h2>Managed LAN to WAN ACL</h2><p>Eight optional MAC block slots. No global firewall switch. Enabling a deny rule disables flow offload.</p>'
            '<button id="acl-refresh" type="button">Read managed rules</button><pre id="acl-result" role="status"></pre>'
            '<form id="acl-form"><label>Slot<select id="acl-slot"><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option><option>6</option><option>7</option><option>8</option></select></label>'
            '<label>Client MAC<input id="acl-mac" maxlength="17" placeholder="aa:bb:cc:dd:ee:ff"></label>'
            '<label><input id="acl-enabled" type="checkbox">Enable block</label>'
            '<button id="acl-save" disabled>Save slot</button><button id="acl-toggle" type="button" disabled>Change enabled state</button><button id="acl-delete" type="button" disabled>Delete slot</button></form></article>'
            + uplink_panel +
            '<article><h2>Scheduled internet access (UTC)</h2><p>Eight optional per-device LAN-to-WAN block intervals; existing connections may not be interrupted. Overnight interval requires two slots. No global switch.</p>'
            '<button id="parent-refresh" type="button">Read schedules</button><pre id="parent-result" role="status"></pre>'
            '<form id="parent-form"><label>Slot<select id="parent-slot"><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option><option>6</option><option>7</option><option>8</option></select></label>'
            '<label>MAC<input id="parent-mac" maxlength="17"></label><label>Block start UTC<input id="parent-start" type="time" required></label><label>Block end UTC<input id="parent-stop" type="time" required></label>'
            '<label>Days (UTC)<select id="parent-days" multiple required><option>Monday</option><option>Tuesday</option><option>Wednesday</option><option>Thursday</option><option>Friday</option><option>Saturday</option><option>Sunday</option></select></label>'
            '<label><input id="parent-enabled" type="checkbox">Enable schedule</label><button id="parent-save" disabled>Save schedule</button><button id="parent-toggle" type="button" disabled>Change enabled state</button><button id="parent-delete" type="button" disabled>Delete schedule</button></form></article>'
            '<article><h2>Optional OpenVPN client / storage</h2><p>OpenVPN requires an installed, preconfigured native TLS client. No key upload or automatic network restart. SMB inventory only; no public share setup.</p>'
            '<button id="vpn-refresh" type="button">Read OpenVPN</button><p id="vpn-result" role="status"></p>'
            '<button id="vpn-toggle" type="button" disabled>Change OpenVPN startup</button>'
            '<button id="smb-refresh" type="button">Read SMB availability</button><p id="smb-result" role="status"></p></article>'
            '<article><h2>Optional tunnel inventory</h2><p>Existing named N2N and Shadowsocks profiles only. No credentials or tunnel setup. Configured profiles do not prove working tunnels.</p>'
            '<button id="tunnel-refresh" type="button">Read optional profiles</button><pre id="tunnel-result" role="status"></pre></article>'
            '<article><h2>Managed policy observations</h2><p>Read-only managed configuration inventory. Packet enforcement is not verified.</p>'
            '<button id="policy-read-refresh" type="button">Read policy observations</button><pre id="policy-read-result" role="status"></pre></article>'
            '<article><h2>Legacy VPN and MPTCP observations</h2><p>Read-only configuration and link observations; no credentials, tunnel activation or aggregation proof.</p>'
            '<button id="legacy-read-refresh" type="button">Read legacy observations</button><pre id="legacy-read-result" role="status"></pre></article>'
            '<article><h2>Native mesh observation</h2><p>Passive driver inventory only. No mesh configuration or WPS script. Observed stations do not establish a working topology.</p>'
            '<button id="mesh-refresh" type="button">Read mesh interfaces</button><pre id="mesh-result" role="status"></pre></article>'
            '<article><h2>Manual reboot</h2><p>Explicit owner action only. All connections will be interrupted. Firmware verification and restore must be idle. No automatic retry.</p>'
            '<button id="reboot-check" type="button">Check availability</button><button id="reboot-now" type="button" disabled>Reboot router now</button><p id="reboot-result" role="status"></p></article>'
            '<article><h2>Legacy VPN startup retirement</h2><p>Existing named PPTP, L2TP and N2N profiles only. Disable startup without altering credentials or live connections. Enabling and provisioning are not supported.</p>'
            '<button id="legacy-vpn-refresh" type="button">Read profiles</button><label>Profile<select id="legacy-vpn-profile"></select></label>'
            '<button id="legacy-vpn-disable" type="button" disabled>Disable at next boot</button><p id="legacy-vpn-result" role="status"></p></article>'
            '<article><h2>Optional SMB startup</h2><p>Disable an existing Samba4 or ksmbd service at next boot. No share creation, credential changes or live restart.</p>'
            '<button id="smb-startup-refresh" type="button">Read startup state</button><button id="smb-startup-disable" type="button" disabled>Disable startup</button><p id="smb-startup-result" role="status"></p></article>'
            '<article><h2>Factory reset readiness</h2><p>Read-only preflight. Factory reset remains locked until recovery and initial configuration are verified.</p>'
            '<button id="reset-check" type="button">Check readiness</button><pre id="reset-result" role="status"></pre></article>'
            + backup_panel +
            '<article><h2>Release maintenance</h2><p>Only an explicitly approved signed release permits execution. Development images remain locked.</p>'
            '<button id="release-refresh" type="button">Check release availability</button>'
            '<label>Approved firmware BIN<input type="file" id="release-image" accept=".bin"></label>'
            '<button id="release-manual" type="button" disabled>Verify approved BIN</button>'
            '<button id="release-ota" type="button" disabled>Verify approved online release</button>'
            '<button id="release-apply" type="button" disabled>Install verified release</button>'
            '<button id="release-reset" type="button" disabled>Factory reset</button><p id="release-result" role="status"></p></article>'
            '<article><h2>Firmware verification (no install)</h2><form id="firmware-form">'
            '<label>Firmware BIN<input id="firmware-image" type="file" accept=".bin" required></label>'
            '<label>Expected SHA-256<input id="firmware-sha" maxlength="64" required></label>'
            '<button id="firmware-submit">Verify only</button></form><p id="firmware-result" role="status"></p></article></main>'
            '<script src="sms-codec.js"></script><script src="sms-center.js"></script>'
            '<script src="dns-settings.js"></script><script src="tools.js"></script><script src="wifi-observation.js"></script><script src="guest-check.js"></script><script src="uplink.js"></script><script src="backup.js"></script><script src="release-maintenance.js"></script></body></html>')
        from frontend.service_navigation import add_navigation
        service_page = tools / "index.html"
        service_page.write_text(add_navigation(service_page.read_text()))
        landing = files / "www/index.html"
        html = landing.read_text()
        if html.count("</body>") != 1:
            raise ValueError("OEM landing link anchor changed")
        landing.write_text(html.replace("</body>", '<a href="/oem-tools/" style="position:fixed;right:12px;bottom:12px;z-index:9999;background:#2468a5;color:white;padding:8px;border-radius:4px">SMS / DNS / Backup</a></body>'))
        (cgi.parent / "veci2-backup").write_text("#!/bin/sh\nexec /usr/libexec/oem-updated/shared-backup\n")
        (cgi.parent / "veci2-backup").chmod(0o755)
        shutil.copyfile(shared / "cgi-bin/veci2-restore", cgi.parent / "veci2-restore")
        (cgi.parent / "veci2-restore").chmod(0o755)
        verify = adapter.parent / "shared-verify"
        shutil.copyfile(shared / "cgi-bin/veci2-verify", verify)
        verify.chmod(0o755)
        verify_gate = cgi.parent / "oem-verify"
        shutil.copyfile(HERE / "backend/verify-only.sh", verify_gate)
        verify_gate.chmod(0o755)
        maintenance = cgi.parent / "oem-maintenance"
        shutil.copyfile(HERE / "backend/release-maintenance.sh", maintenance)
        maintenance.chmod(0o755)
        shutil.copyfile(HERE / "frontend/release-maintenance.js", tools / "release-maintenance.js")
        subprocess.run(["sh", "-n", str(maintenance)], check=True)
        for script in (cgi, adapter, writer, diagnostics, home_adapter, backup, verify, verify_gate, cgi.parent / "veci2-backup", cgi.parent / "veci2-restore"):
            subprocess.run(["sh", "-n", str(script)], check=True)
        acl = files / "usr/share/rpcd/acl.d/oem-updated.json"
        acl.parent.mkdir(parents=True)
        acl.write_text(json.dumps({"oem-updated-read": {
            "description": "Authenticated OEM read-only development API",
            "read": {"ubus": {"oem.updated": ["read"]}}},
            "oem-updated-write": {"description": "Authenticated OEM configuration API",
                "write": {"ubus": {"oem.updated": ["write"]}}},
            "oem-maintenance-admin": {
                "description": "Release-approved explicit factory reset",
                "write": {"ubus": {"oem.updated": ["factoryReset"]}}},
            "oem-password-admin": {
                "description": "Rotate root password after current credential verification",
                "write": {"ubus": {"rpc-sys": ["password_set"]}}}}, indent=2)+"\n")
        defaults = files / "etc/uci-defaults/97-oem-updated-https"
        defaults.parent.mkdir(parents=True)
        shutil.copyfile(HERE / "backend/97-oem-updated-https", defaults)
        defaults.chmod(0o755)
        subprocess.run(["sh", "-n", str(defaults)], check=True)
        (pkg / "Makefile").write_text(MAKEFILE)
        m.update({"reference_sha256":image_digest, "original_asset_digest":asset_digest,
                  "transport_patch": {"path":APP, "before":sha(original.encode()),
                                      "after":sha(code.encode()), "cgi_routes_rewritten":routed},
                  "backend_ready":False, "flash_allowed":False,
                  "openwrt_pin":OPENWRT_BASE})
        from frontend.legacy_request_audit import audit
        m["retired_literal_operation_audit"] = {
            "operations": audit(files / "www"),
            "literal_requests_found": 0,
            "browser_uat": "not_run",
        }
        (pkg / "development-manifest.json").write_text(json.dumps(m, indent=2)+"\n")
        shutil.copytree(pkg, out)
    print("OEM_UPDATED_PACKAGE_STAGED=YES")
    print("OEM_UI_TRANSPORT_PATCH=PASS")
    print("FIRMWARE_BUILT=NO")
    print("FLASH_ALLOWED=NO")

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("image",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    stage(a.image,a.out)
