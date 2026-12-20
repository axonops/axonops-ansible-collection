#!/bin/sh
# Reads facts about the running Cassandra process. It changes nothing.
# Prints one "name=value" line for each fact, and nothing if Cassandra is not running.
PATH=/usr/bin:$PATH

for dir in /proc/[0-9]*; do
  main=$(tr '\0' '\n' < "$dir/cmdline" 2>/dev/null | grep -E '^(org\.apache\.cassandra\.service\.CassandraDaemon|com\.datastax\.bdp\.DseModule)$')
  [ -n "$main" ] || continue

  args=$(tr '\0' '\n' < "$dir/cmdline")
  classpath=$(printf '%s\n' "$args" | grep -A1 -E '^(-cp|-classpath|--class-path)$' | sed -n 2p | tr ':' '\n')
  [ -n "$classpath" ] || classpath=$(tr '\0' '\n' < "$dir/environ" | sed -n 's/^CLASSPATH=//p' | tr ':' '\n')
  java=$(readlink "$dir/exe")

  echo "main=$main"
  echo "user=$(stat -c %U "$dir")"
  echo "group=$(stat -c %G "$dir")"
  echo "version=$(printf '%s\n' "$classpath" | sed -n 's|^.*/apache-cassandra-\([0-9][0-9.]*[0-9]\)\.jar$|\1|p' | head -n 1)"
  echo "java=$("$java" -version 2>&1 | sed -n 's/^.* version "\([^"]*\)".*$/\1/p' | head -n 1)"
  home=$(printf '%s\n' "$classpath" | sed -n 's|/lib/apache-cassandra-[0-9.]*\.jar$||p' | head -n 1)
  if [ -n "$home" ] && [ -x "$home/bin/nodetool" ]; then echo "nodetool=$(cd "$home/bin" && pwd)/nodetool"; else echo "nodetool=$(command -v nodetool)"; fi
  echo "service=$(sed -n 's|^.*/\([^/]*\)\.service$|\1|p' "$dir/cgroup" | head -n 1)"
  echo "agents=$(printf '%s\n' "$args" | grep -c '^-javaagent:/usr/share/axonops/')"
  printf '%s\n' "$classpath" | while read -r entry; do
    if [ -f "$entry/cassandra.yaml" ]; then
      echo "config_dir=$(cd "$entry" && pwd)"
      break
    fi
  done
  break
done
