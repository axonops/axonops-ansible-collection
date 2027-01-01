#!/bin/sh
# Reads facts about the running Cassandra process. It changes nothing.
# Prints one "name=value" line for each fact, and nothing if Cassandra is not running.
PATH=/usr/bin:$PATH
# The tests point this at a stand-in for /proc.
proc=${INSPECT_CASSANDRA_PROC:-/proc}

for dir in "$proc"/[0-9]*; do
  main=$(tr '\0' '\n' < "$dir/cmdline" 2>/dev/null | grep -E '^(org\.apache\.cassandra\.service\.CassandraDaemon|com\.datastax\.bdp\.DseModule)$')
  [ -n "$main" ] || continue

  args=$(tr '\0' '\n' < "$dir/cmdline")
  classpath=$(printf '%s\n' "$args" | grep -A1 -E '^(-cp|-classpath|--class-path)$' | sed -n 2p | tr ':' '\n')
  [ -n "$classpath" ] || classpath=$(tr '\0' '\n' < "$dir/environ" | sed -n 's/^CLASSPATH=//p' | tr ':' '\n')
  # After a Java package upgrade the running binary shows as "(deleted)".
  java=$(readlink "$dir/exe"); java=${java% (deleted)}
  jhome=$(dirname "$(dirname "$java")")
  java_version=""
  for release in "$jhome/release" "$(dirname "$jhome")/release"; do
    if [ -f "$release" ]; then
      java_version=$(sed -n 's/^JAVA_VERSION="\(.*\)"$/\1/p' "$release")
      break
    fi
  done
  [ -n "$java_version" ] || java_version=$("$java" -version 2>&1 | sed -n 's/^.* version "\([^"]*\)".*$/\1/p' | head -n 1)

  echo "main=$main"
  echo "pid=${dir#"$proc"/}"
  # Supplementary group ids of the process, as ps and /proc show them.
  echo "groups=$(sed -n 's/^Groups:[[:space:]]*//p' "$dir/status" | tr -s ' \t' ' ' | sed 's/ $//')"
  # Effective user and group of the process. The owner of /proc/<pid> is root for a process
  # that is not dumpable, so the ids come from the status file.
  uid=$(awk '/^Uid:/ {print $3}' "$dir/status")
  gid=$(awk '/^Gid:/ {print $3}' "$dir/status")
  user=$(getent passwd "$uid" 2>/dev/null | cut -d: -f1)
  group=$(getent group "$gid" 2>/dev/null | cut -d: -f1)
  echo "user=${user:-$uid}"
  echo "group=${group:-$gid}"
  echo "version=$(printf '%s\n' "$classpath" | sed -n 's|^.*/apache-cassandra-\([0-9][0-9.]*[0-9]\)\.jar$|\1|p' | head -n 1)"
  echo "java=$java_version"
  # nodetool runs with a clean environment, so it gets the Java of the running Cassandra.
  if [ -x "$jhome/bin/java" ]; then echo "java_home=$jhome"; fi
  home=$(printf '%s\n' "$classpath" | sed -n 's|/lib/apache-cassandra-[0-9.]*\.jar$||p' | head -n 1)
  if [ -n "$home" ] && [ -x "$home/bin/nodetool" ]; then echo "nodetool=$(cd "$home/bin" && pwd)/nodetool"; else echo "nodetool=$(command -v nodetool)"; fi
  echo "service=$(sed -n 's|^.*/\([^/]*\)\.service$|\1|p' "$dir/cgroup" | head -n 1)"
  echo "agents=$(printf '%s\n' "$args" | grep -c '^-javaagent:/usr/share/axonops/')"
  # Settings on the command line win over cassandra.yaml; the JVM uses the last value of each.
  echo "native_port=$(printf '%s\n' "$args" | sed -n 's/^-Dcassandra\.native_transport_port=\([0-9][0-9]*\)$/\1/p' | tail -n 1)"
  echo "config_file=$(printf '%s\n' "$args" | sed -n 's/^-Dcassandra\.config=//p' | tail -n 1 | sed 's|^file:||; s|^//||')"
  printf '%s\n' "$classpath" | while read -r entry; do
    if [ -f "$entry/cassandra.yaml" ]; then
      echo "config_dir=$(cd "$entry" && pwd)"
      echo "config_real=$(cd "$entry" && pwd -P)"
      break
    fi
  done
  break
done
