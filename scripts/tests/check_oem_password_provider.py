"""Run the pinned rpcd handler on the host with a synthetic shadow entry and passwd child."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

REVISION = "d99f703e4035d03fbcfbada3cb697db346c2b984"
PATCH = Path(__file__).resolve().parents[2] / "rebuild/veci-v2/packages/veci-v2-runtime/rpcsys-password-only.patch"

def check(source, prefix):
    git = ["git", "-C", str(source)]
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        for file in ("sys.c", "CMakeLists.txt"):
            (work/file).write_bytes(subprocess.check_output(git + ["show", REVISION + ":" + file]))
        subprocess.run(["patch", "-s", "--fuzz=0", "-p1", "-i", str(PATCH)], cwd=work, check=True)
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
    return rpc_cgi_password_set(NULL,NULL,NULL,NULL,input.head);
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
        print(f"Restricted rpcd password provider: {len(cases)} host cases passed")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rpcd_source", type=Path)
    parser.add_argument("libubox_prefix", type=Path)
    args = parser.parse_args()
    check(args.rpcd_source, args.libubox_prefix)
