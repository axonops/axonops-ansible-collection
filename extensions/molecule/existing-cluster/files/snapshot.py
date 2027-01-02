#!/usr/bin/env python3
"""Writes the state of a server to a JSON file: packages, users, groups, files,
kernel settings and the running Cassandra process. Only reads."""
import hashlib, json, os, subprocess, sys

SCAN = ["/etc", "/opt", "/srv", "/usr/local", "/usr/share/axonops", "/usr/share/keyrings",
        "/usr/lib/systemd/system", "/var/lib/axonops", "/var/log/axonops"]
# The playbooks run nodetool as the Cassandra user, and nodetool keeps its
# command history in that user's home (/srv/cass in the tar test hosts).
SKIP = ["/srv/cass/data", "/srv/cass/logs", "/srv/cass/.cassandra", "/etc/ssl/certs"]


def packages():
    try:
        out = subprocess.run(["dpkg-query", "-W", "-f", "${Package} ${Version} ${db:Status-Abbrev}\n"],
                             capture_output=True, text=True, check=True).stdout
        return {l.split()[0]: l.split()[1] for l in out.splitlines() if l.split()[-1].startswith("i")}
    except FileNotFoundError:
        out = subprocess.run(["rpm", "-qa", "--qf", "%{NAME} %{VERSION}-%{RELEASE}\n"],
                             capture_output=True, text=True, check=True).stdout
        return dict(l.split() for l in out.splitlines())


def table(path):
    with open(path) as f:
        return {l.split(":")[0]: l.strip() for l in f if l.strip()}


def files():
    result = {}
    for top in SCAN:
        for root, dirs, names in os.walk(top):
            dirs[:] = [d for d in dirs if os.path.join(root, d) not in SKIP]
            for name in names:
                path = os.path.join(root, name)
                st = os.lstat(path)
                if os.path.islink(path):
                    result[path] = "link " + os.readlink(path)
                elif os.path.isfile(path):
                    with open(path, "rb") as f:
                        digest = hashlib.md5(f.read()).hexdigest()
                    result[path] = "%o %d:%d %s" % (st.st_mode & 0o7777, st.st_uid, st.st_gid, digest)
    return result


def kernel():
    result = {}
    for top in ["/proc/sys/vm", "/proc/sys/net/ipv4", "/proc/sys/fs"]:
        for name in sorted(os.listdir(top)):
            try:
                with open(os.path.join(top, name)) as f:
                    result[top + "/" + name] = f.read().strip()
            except OSError:
                pass
    for volatile in ["/proc/sys/fs/file-nr", "/proc/sys/fs/inode-nr", "/proc/sys/fs/inode-state", "/proc/sys/fs/dentry-state",
                     "/proc/sys/fs/aio-nr", "/proc/sys/fs/dentry-negative"]:
        result.pop(volatile, None)
    return result


def cassandra():
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                args = f.read().decode(errors="replace").split("\0")
            with open("/proc/%s/stat" % pid) as f:
                started = f.read().rsplit(")", 1)[1].split()[19]
        except OSError:
            continue
        if "org.apache.cassandra.service.CassandraDaemon" in args:
            return {"pid": pid, "started": started,
                    "agents": len([a for a in args if a.startswith("-javaagent:/usr/share/axonops/")])}
    return {}


json.dump({"packages": packages(), "users": table("/etc/passwd"), "groups": table("/etc/group"),
           "files": files(), "kernel": kernel(), "cassandra": cassandra()},
          open(sys.argv[1], "w"), indent=1, sort_keys=True)
