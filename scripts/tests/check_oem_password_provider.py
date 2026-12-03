"""Run the pinned rpcd handler on the host with a synthetic shadow entry and passwd child."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

REVISION = "d99f703e4035d03fbcfbada3cb697db346c2b984"
PATCH = Path(__file__).resolve().parents[2] / "rebuild/veci-v2/packages/veci-v2-runtime/rpcsys-password-only.patch"

REVOKE = PATCH.parents[3] / "oem-updated/backend/rpcd-revoke-root-sessions.patch"

def check(source, prefix):
    git = ["git", "-C", str(source)]
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        for file in ("sys.c", "CMakeLists.txt", "main.c", "plugin.c", "session.c", "include/rpcd/plugin.h", "include/rpcd/session.h"):
            (work/file).parent.mkdir(parents=True, exist_ok=True)
            (work/file).write_bytes(subprocess.check_output(git + ["show", REVISION + ":" + file]))
        subprocess.run(["patch", "-s", "--fuzz=0", "-p1", "-i", str(PATCH)], cwd=work, check=True)
        subprocess.run(["patch", "-s", "--fuzz=0", "-p1", "-i", str(REVOKE)], cwd=work, check=True)
        code = (work/"sys.c").read_text()
        policy = code[code.index("enum {"):code.index("enum {\n\tRPC_UPGRADE_KEEP")]
        body = code[code.index("static int\nrpc_errno_status"):code.index("static bool\nis_all_or_world")]
        entrypoint = 'const char *const passwd = "/bin/passwd";'
        assert body.count(entrypoint) == 1
        child = work / "mock-passwd"
        child.write_text('#!/bin/sh\n[ "$#" = 1 ] && [ "$1" = root ] || exit 9\n'
                         'IFS= read -r a && IFS= read -r b && [ "$a" = "$b" ] && '
                         '[ "$a" = synthetic-next ] || exit 8\nexit "$CHILD_RC"\n')
        child.chmod(0o700)
        body = body.replace(entrypoint, 'const char *const passwd = ' + json.dumps(str(child)) + ';')
        harness = r"""
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <stdbool.h>
#include <string.h>
#include <signal.h>
#include <time.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <shadow.h>
#include <crypt.h>
#include <libubox/blobmsg.h>
struct ubus_context; struct ubus_object; struct ubus_request_data;
enum { UBUS_STATUS_UNKNOWN_ERROR=1, UBUS_STATUS_INVALID_ARGUMENT,
       UBUS_STATUS_NOT_FOUND, UBUS_STATUS_PERMISSION_DENIED };
static struct spwd fake_shadow;
#define getspnam(user) (&fake_shadow)
static int revoke_count;
static bool prepare(void) { return getenv("PREPARE_FAIL") == NULL; }
static void mark_revoked(void) { revoke_count++; }
static struct { bool (*prepare_root_rotation)(void); void (*revoke_root_logins)(void); } daemon_ops = { prepare, mark_revoked }, *ops = &daemon_ops;
#define uloop_done() ((void)0)
"""
        main = r"""
int main(int argc,char **argv) {
    if (argc != 4) return 100;
    fake_shadow.sp_pwdp=strdup(crypt("synthetic-old","$6$sample$"));
    struct blob_buf input={0};
    blob_buf_init(&input,0);
    blobmsg_add_string(&input, "user",argv[1]);
    blobmsg_add_string(&input, "current",argv[2]);
    blobmsg_add_string(&input, "password",argv[3]);
    int result = rpc_cgi_password_set(NULL,NULL,NULL,NULL,input.head);
    if (revoke_count != (result == 0)) return 101;
    return result;
}
"""
        (work/"check.c").write_text(harness + policy + body + main)
        subprocess.run(["cc", "-Wall", "-Werror", "-I"+str(prefix/"include"), str(work/"check.c"),
                        "-L"+str(prefix/"lib"), "-Wl,-rpath,"+str(prefix/"lib"), "-lubox", "-lcrypt",
                        "-o", str(work/"check")], check=True)
        cases = [("root","synthetic-old","synthetic-next",0,0),
                 ("root","wrong","synthetic-next",0,4),
                 ("other","synthetic-old","synthetic-next",0,2),
                 ("root","synthetic-old","synthetic-old",0,2),
                 ("root","synthetic-old","short",0,2),
                 ("root","synthetic-old","new-with\nnewline",0,2),
                 ("root","synthetic-old","synthetic-next",7,1)]
        for user, current, secret, child_rc, expected in cases:
            result = subprocess.run([str(work/"check"), user, current, secret],
                                    env=dict(os.environ, CHILD_RC=str(child_rc)), timeout=5)
            if result.returncode != expected:
                raise RuntimeError(f"Unexpected provider exit {result.returncode}, expected {expected}")
        assert subprocess.run([str(work/"check"), "root", "synthetic-old", "synthetic-next"],
                              env=dict(os.environ, CHILD_RC="0", PREPARE_FAIL="1"), timeout=5).returncode == 1
        print("Failed snapshot cleanup refused password change")
        check_sessions(work, prefix)
        print(f"Restricted rpcd password provider: {len(cases)} host cases passed")

def check_sessions(work, prefix):
    session = (work/"session.c").read_text()
    harness = r"""
#include <libubox/avl.h>
#include <libubox/avl-cmp.h>
#include <assert.h>
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>
#define RPC_SID_LEN 32
#define RPC_DEFAULT_SESSION_ID "00000000000000000000000000000000"
#define RPC_SESSION_DIRECTORY "snapshots"
struct rpc_session {struct avl_node avl; char id[33]; bool independent_password;};
static struct avl_tree sessions;
static unsigned removed;
static void rpc_session_destroy(struct rpc_session *ses) {
    removed++;
    avl_delete(&sessions, &ses->avl);
}
"""
    def section(start, end):
        return session[session.index(start):session.index(end,session.index(start))]
    functions = (section("static bool\nrpc_validate_sid", "static int\nrpc_blob_to_file")
                 + section("static void\nrpc_session_note_credentials", "static int\nrpc_handle_login")
                 + section("bool rpc_session_prepare_root_rotation", "void rpc_session_freeze"))
    main = r"""
int main(void) {
    struct rpc_session rows[8] = {0};
    avl_init(&sessions, avl_strcmp, false, NULL);
    for (int i=0; i<8; i++) {
        snprintf(rows[i].id, sizeof(rows[i].id), "%032x", i);
        rows[i].avl.key=rows[i].id;
        assert(!avl_insert(&sessions, &rows[i].avl));
    }
    rpc_session_note_credentials(&rows[1],false,"root","other");
    rpc_session_note_credentials(&rows[2],false,"console","$p$root");
    rpc_session_note_credentials(&rows[3],false,"staff","$6$independent$hash");
    rpc_session_note_credentials(&rows[4],false,"admin","$p$root");
    rpc_session_note_credentials(&rows[4],true,"staff","$6$independent$hash");
    /* row 5 is a thawed or unbound session, row 6 has no credential. */
    rpc_session_note_credentials(&rows[6],false,"guest","");
    /* Shadow references can recursively point at the root account. */
    rpc_session_note_credentials(&rows[7],false,"staff","$p$staff");
    rpc_session_revoke_root_logins();
    assert(removed==6 && sessions.count==2);
    assert(avl_find(&sessions,rows[0].id) && avl_find(&sessions,rows[3].id));
    assert(rpc_session_prepare_root_rotation());
    assert(mkdir("snapshots",0700)==0);
    assert(close(creat("snapshots/abcdef1234567890abcdef1234567890",0600))==0);
    assert(close(creat("snapshots/keep-marker",0600))==0);
    assert(rpc_session_prepare_root_rotation());
    assert(access("snapshots/abcdef1234567890abcdef1234567890",F_OK)<0);
    assert(!access("snapshots/keep-marker",F_OK));
    assert(mkdir("snapshots/abcdef1234567890abcdef1234567890",0700)==0);
    assert(!rpc_session_prepare_root_rotation());
    return 0;
}
"""
    (work/"sessions-check.c").write_text(harness + functions + main)
    subprocess.run(["cc", "-Wall","-Werror","-I"+str(prefix/"include"),"sessions-check.c",
                    "-L"+str(prefix/"lib"),"-Wl,-rpath,"+str(prefix/"lib"),"-lubox",
                    "-o","sessions-check"],cwd=work,check=True)
    subprocess.run(["./sessions-check"],cwd=work,check=True)
    print("Native AVL revocation preserved public and independent login; stale snapshot cleanup passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rpcd_source", type=Path)
    parser.add_argument("libubox_prefix", type=Path)
    args = parser.parse_args()
    check(args.rpcd_source, args.libubox_prefix)
