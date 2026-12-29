"""The plan of upgrade_agents and the facts that inspect_cassandra.sh reads from the process."""
import json
import os
import pathlib
import subprocess

import pytest

PLAYBOOKS = pathlib.Path(__file__).resolve().parents[3] / "playbooks"

POLICY = """{name}:
  Installed: {installed}
  Candidate: {candidate}
  Version table:
{table}"""


def policy(name, installed, candidate, versions):
    """apt-cache policy output; versions are newest first, as apt prints them."""
    lines = []
    for version in versions:
        lines.append((" *** " if version == installed else "     ") + version + " 500")
        lines.append("        500 https://packages.axonops.com/apt axonops-apt/main amd64 Packages")
        if version == installed:
            lines.append("        100 /var/lib/dpkg/status")
    return POLICY.format(name=name, installed=installed, candidate=candidate, table="\n".join(lines))


def result(name, pin, stdout):
    return {"item": {"name": name, "pin": pin}, "stdout": stdout, "stdout_lines": stdout.splitlines()}


@pytest.fixture
def plan(run_playbook, tmp_path):
    """Run tasks/plan_agents.yml for one agent and return the exit code, the output and the plan."""

    def run(os_family, installed, pin, stdout, name="axon-agent"):
        out = tmp_path / "plan.json"
        code, output = run_playbook(
            [{"ansible.builtin.include_tasks": str(PLAYBOOKS / "tasks" / "plan_agents.yml")},
             {"ansible.builtin.copy": {"dest": str(out), "content": "{{ _upgrade_agents_plan | to_json }}"}}],
            {"_os_family": os_family, "_packages": [{"name": name, "pin": pin}],
             "_installed_packages": {name: [{"version": installed}]},
             "_repository": {"results": [result(name, pin, stdout)]}})
        return code, output, (json.loads(out.read_text())[0] if code == 0 else None)

    return run


@pytest.mark.parametrize("os_family, installed, pin, stdout, target, change", [
    # Without a pin: the newest version, when it is newer.
    ("Debian", "2.0.35", "", policy("axon-agent", "2.0.35", "2.0.36", ["2.0.36", "2.0.35"]), "2.0.36", True),
    ("Debian", "2.0.36", "", policy("axon-agent", "2.0.36", "2.0.36", ["2.0.36", "2.0.35"]), "2.0.36", False),
    ("RedHat", "2.0.35", "", "2.0.36-1\n", "2.0.36", True),
    ("RedHat", "2.0.36", "", "2.0.36-1\n", "2.0.36", False),
    # A pin without the revision gets the repository string that apt needs.
    ("Debian", "1.1.1-1", "1.1.2", policy("j", "1.1.1-1", "1.1.2-1", ["1.1.2-1", "1.1.1-1"]), "1.1.2-1", True),
    ("Debian", "2.0.35", "2.0.36", policy("axon-agent", "2.0.35", "2.0.36", ["2.0.36", "2.0.35"]), "2.0.36", True),
    # The agent role adds -1 on Rocky Linux and RHEL, so the target has no revision there.
    ("RedHat", "2.0.35", "2.0.36-1", "2.0.36-1\n2.0.35-1\n", "2.0.36", True),
    ("RedHat", "2.0.35", "2.0.36", "2.0.36-1\n2.0.35-1\n", "2.0.36", True),
    # A pin at the installed version changes nothing, also when the repository no longer has it.
    ("RedHat", "2.0.35", "2.0.35", "2.0.36-1\n", "2.0.35", False),
    ("Debian", "2.0.35-1", "2.0.35", policy("axon-agent", "2.0.35-1", "2.0.36", ["2.0.36"]), "2.0.35-1", False),
])
def test_target(plan, os_family, installed, pin, stdout, target, change):
    code, output, entry = plan(os_family, installed, pin, stdout)
    assert code == 0, output
    assert entry == {"name": "axon-agent", "installed": installed, "target": target, "change": change}


@pytest.mark.parametrize("os_family, installed, pin, stdout, message", [
    ("Debian", "2.0.35", "9.9.9", policy("axon-agent", "2.0.35", "2.0.36", ["2.0.36", "2.0.35"]),
     "axon-agent 9.9.9 was not found in the AxonOps repository on localhost. Nothing was changed."),
    ("Debian", "2.0.35", "2.0.3", policy("axon-agent", "2.0.35", "2.0.36", ["2.0.36", "2.0.35"]),
     "Refusing to downgrade axon-agent on localhost from 2.0.35 to 2.0.3. Nothing was changed."),
    # The agent role can only install revision 1 on Rocky Linux and RHEL.
    ("RedHat", "2.0.35", "2.0.36", "2.0.36-2\n",
     "axon-agent 2.0.36 was not found in the AxonOps repository on localhost. Nothing was changed."),
    ("RedHat", "2.0.35", "2.0.36-1", "", "axon-agent 2.0.36-1 was not found in the AxonOps repository on localhost."),
    ("Debian", "2.0.35", "", policy("axon-agent", "2.0.35", "(none)", []),
     "axon-agent was not found in the AxonOps repository on localhost. Nothing was changed."),
    ("RedHat", "2.0.35", "", "", "axon-agent was not found in the AxonOps repository on localhost. Nothing was changed."),
])
def test_refused(plan, os_family, installed, pin, stdout, message):
    code, output, _ = plan(os_family, installed, pin, stdout)
    assert code != 0
    assert message in output


@pytest.fixture
def inspect(tmp_path):
    """Run inspect_cassandra.sh on a stand-in for /proc with one Cassandra process."""

    def run(args):
        proc = tmp_path / "proc"
        process = proc / "4242"
        process.mkdir(parents=True)
        jdk = tmp_path / "jdk"
        (jdk / "bin").mkdir(parents=True)
        (jdk / "bin" / "java").write_text("")
        (jdk / "release").write_text('JAVA_VERSION="17.0.9"\n')
        (process / "exe").symlink_to(jdk / "bin" / "java")
        cmdline = ["java"] + args + ["-cp", "/opt/c/conf:/opt/c/lib/apache-cassandra-5.0.2.jar",
                                     "org.apache.cassandra.service.CassandraDaemon"]
        (process / "cmdline").write_bytes(b"\0".join(a.encode() for a in cmdline) + b"\0")
        (process / "environ").write_bytes(b"")
        (process / "status").write_text("Uid:\t999\t999\t999\t999\nGid:\t999\t999\t999\t999\nGroups:\t999\n")
        (process / "cgroup").write_text("0::/system.slice/cassandra.service\n")
        output = subprocess.run(["sh", str(PLAYBOOKS / "files" / "inspect_cassandra.sh")], capture_output=True,
                                text=True, check=True, env={**os.environ, "INSPECT_CASSANDRA_PROC": str(proc)}).stdout
        return dict(line.split("=", 1) for line in output.splitlines())

    return run


def test_process_without_port_or_config(inspect):
    facts = inspect(["-Xmx1G"])
    assert facts["pid"] == "4242"
    assert facts["version"] == "5.0.2"
    assert facts["native_port"] == ""
    assert facts["config_file"] == ""


@pytest.mark.parametrize("args, port, config", [
    (["-Dcassandra.native_transport_port=9142"], "9142", ""),
    (["-Dcassandra.config=file:///etc/c/cassandra.yaml"], "", "/etc/c/cassandra.yaml"),
    (["-Dcassandra.config=file:/etc/c/cassandra.yaml"], "", "/etc/c/cassandra.yaml"),
    (["-Dcassandra.config=/etc/c/cassandra.yaml"], "", "/etc/c/cassandra.yaml"),
    # The JVM uses the last value of a property.
    (["-Dcassandra.native_transport_port=9042", "-Dcassandra.native_transport_port=9242",
      "-Dcassandra.config=file:///a.yaml", "-Dcassandra.config=file:///b.yaml"], "9242", "/b.yaml"),
])
def test_process_port_and_config(inspect, args, port, config):
    facts = inspect(args)
    assert facts["native_port"] == port
    assert facts["config_file"] == config
