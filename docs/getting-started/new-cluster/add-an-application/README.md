Course: [new cluster on AxonOps Cloud](../cloud.md)

# Add an application

Create the trust files for an application with the `pki` role, give the application a database user of its own, and connect from another host as that application.

> [!NOTE]
> This lesson has not been run. The tests of the `pki` role check the trust files with Python and `keytool`, but connect no `cqlsh`, driver or Java application with them. The output in this lesson is an example and does not come from a run of this course.

## What this lesson covers

- What an application needs to connect with TLS
- The files for an application, and why they hold the root CA
- A truststore password from the encrypted file, never on the command line
- A database user for the application
- Adding an application changes no node

## Before starting

The project from [Connect to AxonOps Cloud](../connect-to-cloud/), with three nodes that show `UN` in `nodetool status`.

A host that stands for the application, to test the connection. It needs Python 3, and it must reach port 9042 of the Cassandra servers: see [Firewall rules](../cloud.md#firewall-rules). This lesson calls it the application host, at `192.0.2.30`, with SSH access for `ubuntu` as in [lesson 2](../../02-connect-to-a-server/). It must reach the `node_ip` addresses of the nodes, such as `10.0.0.21`. The control node works too, when the firewall lets it reach port 9042: then use `cp` instead of `scp`, and leave out `ssh`.

The application in this lesson is named `orders`. It writes to the keyspace `shop` of lesson 10.

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) | Adds where the truststore password of each application comes from |
| [`inventory/group_vars/all/vault.yml.example`](inventory/group_vars/all/vault.yml.example) | Adds the database password and the truststore password of `orders` |
| [`playbooks/database-logins.yml`](playbooks/database-logins.yml) | Adds the user `orders_app` |

## What an application needs

The client port accepts TLS only, since lesson 9. An application that connects must check the certificate of the node, like `cqlsh` in lesson 9. For that it needs the CA certificates that signed it. It also needs a database user and its password, since lesson 10.

The CA certificates are public. They hold no key, and an application cannot pose as a node or as another application with them. Cassandra does not ask clients for a certificate in this course, so the application needs no key and no certificate of its own. That would change with mutual TLS, which is not part of this course.

## The files for an application

The playbook `axonops.axonops.issue_client_certificate` of the collection creates the files for one application, under `pki/clients/<name>/` on the control node:

| File | Content | For |
|---|---|---|
| `ca.pem` | The client CA and the root CA, in PEM | Python, the Python driver, `cqlsh`, Node.js |
| `truststore.p12` | The same two certificates in a PKCS12 truststore, with the aliases `client-ca` and `root-ca`. It has a password | Java |
| `truststore.sources` | The SHA-256 fingerprint of each certificate in the truststore | Checking the truststore |

`ca.pem` holds the root CA as well as the client CA. OpenSSL accepts a certificate in the trust store as the end of a chain only when it is self-signed, unless the client sets the partial chain option. The client CA is not self-signed, so a client without that option fails with the client CA alone. Python 3.13 and later set that option in `ssl.create_default_context`.

Why the root goes into the CA file of an application (opinion of the `pki` role): a client without the partial chain option needs it, and a client with it works with it too.

With `pki_client_certificate: true`, the role would also create a key and a certificate for the application, for logins with a client certificate. Plain TLS needs only the trust files, so the client certificate is off by default (opinion of the role). This lesson leaves it off. The full list of files, and which client needs which, is in [Files for an application](../../../roles/pki.md#files-for-an-application) of the `pki` role documentation.

## Add the passwords

Open the encrypted file:

```bash
ansible-vault edit inventory/group_vars/all/vault.yml
```

Keep the ten lines that are there, and add these lines at the end:

```yaml
# The application orders, from lesson 15: its database password and the
# password of its truststore.
vault_orders_app_password: "ReplaceWithALongRandomPassword9"
vault_pki_client_truststore_passwords:
  orders: "ReplaceWithALongRandomPassword10"
```

The whole file is in [`vault.yml.example`](inventory/group_vars/all/vault.yml.example). Save and close the editor. Use 32 letters and digits from a password manager for each, and store a copy there.

- `vault_orders_app_password` is the password of the database user of the application.
- `vault_pki_client_truststore_passwords` holds one truststore password for each application, under its name. `keytool` needs at least 6 characters. A truststore holds public certificates only, so its password protects them against changes, not against reading.

## Where the playbook gets the settings

Add these lines to the end of `inventory/group_vars/cassandra.yml`:

```yaml
# Files for applications. The playbook issue_client_certificate reads this, with
# pki_client_name from -e. Each application has its own truststore password.
pki_client_truststore_password: "{{ vault_pki_client_truststore_passwords[pki_client_name] }}"
```

The playbook of the collection needs three values:

| Variable | Where it comes from |
|---|---|
| `pki_client_name` | The command line, with `-e`. It names the application and its folder |
| `pki_dir` | `inventory/group_vars/cassandra.yml`, from lesson 8 |
| `pki_client_truststore_password` | The line above. It picks the password of the application from the encrypted file |

The playbook runs on the first host of the group `cassandra`, `cass-01`, which has Java for `keytool`. That host is in the group, so it gets `pki_dir` and the line above from `group_vars/cassandra.yml`. `pki_dir` is built from `inventory_dir`, the folder of the inventory of that host, so it points to the `pki` folder of the project, as for the nodes. The CA work runs on the control node, as in lesson 8.

The truststore password must not go on the command line with `-e`: other users of the control node can see a command line in the process list, and the shell keeps it in its history. Only the name of the application goes there. The line reads the password only when the playbook of the collection runs. The other playbooks of the project do not use it.

## Before the run: the trust files of the nodes

The playbook changes no file on a node outside a temporary folder. To see that, write down the checksums of the TLS files on every node first. On the control node:

```bash
ansible cassandra --become -f 1 -m ansible.builtin.shell -a "find /etc/cassandra/tls -type f -exec sha256sum {} + | sort" > /tmp/tls-before.txt
```

`-f 1` works on one node at a time, so the output comes in the same order each time. Ansible asks for the vault password.

## Create the files

```bash
ansible-playbook axonops.axonops.issue_client_certificate -e pki_client_name=orders
```

Ansible asks for the vault password. The first play checks that the group `cassandra` has a host. The second runs on `cass-01`: it reads the client CA and the root CA on the control node, writes `ca.pem`, makes the truststore with `keytool` on `cass-01` in a temporary folder, copies it to the control node, and removes the temporary folder. `keytool` reads the truststore password from a file in that folder, not from its command line. The last task prints `New files in .../pki/clients/orders`. The recap shows `failed=0`.

Check the files, on the control node:

```bash
ls -l pki/clients/orders
cat pki/clients/orders/truststore.sources
```

The folder holds `ca.pem`, `truststore.p12` and `truststore.sources`, and no key. `truststore.sources` holds two fingerprints, one for each CA.

Run the playbook again. The last task now prints `No file changed in .../pki/clients/orders`, and the recap shows `changed=0`.

`pki/` must never reach Git, which the `.gitignore` of lesson 8 already prevents. The files for applications hold no secret, so they can be given to the owner of the application. The truststore password goes to the owner the same way as a database password, for example through a password manager.

## Check that no node changed

```bash
ansible cassandra --become -f 1 -m ansible.builtin.shell -a "find /etc/cassandra/tls -type f -exec sha256sum {} + | sort" > /tmp/tls-after.txt
diff /tmp/tls-before.txt /tmp/tls-after.txt
```

`diff` prints nothing: the trust files and the keys on the nodes are the same as before. Cassandra needs no reload for a new application.

## A database user for the application

Add the user to `cassandra_access_users` in `playbooks/database-logins.yml`, below `ops_dba`:

```yaml
      # The application orders, from lesson 15.
      - name: orders_app
        password: "{{ vault_orders_app_password }}"
        roles: [readwrite]
```

The whole file is in [`playbooks/database-logins.yml`](playbooks/database-logins.yml). `readwrite` gives `SELECT` and `MODIFY` on the keyspace `shop`, as in [Example roles (opinion)](../database-logins/#example-roles-opinion) of lesson 10. An application gets a user of its own with only the rights it needs, not `dbadmin` (opinion of the `cassandra_access` role). Then the user of one application can be changed or turned off without touching the others.

Run the playbook of lesson 10:

```bash
ansible-playbook playbooks/database-logins.yml
```

The role creates `orders_app` and grants it `readwrite`. The rest is already in place. The recap shows `failed=0`.

## Connect as the application

### Copy the CA file

On the control node, copy `ca.pem` to the application host:

```bash
scp pki/clients/orders/ca.pem ubuntu@192.0.2.30:orders-ca.pem
```

### Install cqlsh

On the application host, install `cqlsh` from PyPI in a Python virtual environment, as the `cassandra` role does on the nodes:

```bash
ssh ubuntu@192.0.2.30
sudo apt-get install -y python3-venv
python3 -m venv ~/cqlsh-venv
~/cqlsh-venv/bin/pip install cqlsh
```

`python3-venv` is the package name on Ubuntu and Debian. On other systems the package can have another name.

### Settings for cqlsh

```bash
mkdir -p ~/.cassandra
mv ~/orders-ca.pem ~/.cassandra/orders-ca.pem
cat > ~/.cassandra/cqlshrc <<'EOF'
[connection]
ssl = true

[ssl]
certfile = ~/.cassandra/orders-ca.pem
validate = true
EOF
```

These are the settings of lesson 9, with the CA file of the application.

### Log in

```bash
~/cqlsh-venv/bin/cqlsh 10.0.0.21 -u orders_app -e "INSERT INTO shop.orders (id, item) VALUES (2, 'pen'); SELECT * FROM shop.orders;"
```

`cqlsh` asks for the password of `orders_app`. To see it, run `ansible-vault view inventory/group_vars/all/vault.yml` on the control node, or take it from the password manager. An example of the output, not from a run of this course:

```text
Password:

 id | item
----+------
  1 | book
  2 | pen

(2 rows)
```

The connection uses TLS, checked with `ca.pem`, and the login of the application. The address is the `node_ip` of `cass-01`. The application host must reach it.

## Check the Java truststore

`keytool` comes with Java, which the nodes have. Copy the truststore to `cass-02`, on the control node:

```bash
scp pki/clients/orders/truststore.p12 ubuntu@192.0.2.22:orders-truststore.p12
```

On `cass-02`:

```bash
keytool -list -keystore ~/orders-truststore.p12
```

When the shell reports `keytool: command not found`, use the `keytool` next to `java`:

```bash
"$(dirname "$(readlink -f "$(command -v java)")")/keytool" -list -keystore ~/orders-truststore.p12
```

`keytool` asks for the truststore password. Enter the value of `orders` under `vault_pki_client_truststore_passwords`. Never pass it with `-storepass`, which puts it on the command line. An example of the output, shortened, not from a run of this course:

```text
Enter keystore password:
Keystore type: PKCS12
Keystore provider: SUN

Your keystore contains 2 entries

client-ca, Dec 25, 2026, trustedCertEntry,
Certificate fingerprint (SHA-256): 4F:1A:...:9C
root-ca, Dec 25, 2026, trustedCertEntry,
Certificate fingerprint (SHA-256): 1C:7E:...:3B
```

Two entries, `client-ca` and `root-ca`, both `trustedCertEntry`. Each fingerprint is one of the two lines of `truststore.sources`. `keytool` can list the entries in another order. Then remove the copy: `rm ~/orders-truststore.p12`.

## Run it again

Back on the control node:

```bash
ansible-playbook playbooks/database-logins.yml
```

The recap should show `changed=0`.

## If something goes wrong

| Message | Cause |
|---|---|
| `'dict object' has no attribute 'orders'`, or a similar message about `vault_pki_client_truststore_passwords` | The encrypted file has no truststore password under the name of the application |
| `pki_client_truststore_password is empty or shorter than 6 characters.` | The truststore password is too short |
| `Set pki_client_name and pki_dir in the inventory or with -e.` | `-e pki_client_name=orders` is missing, or `pki_dir` is not in `inventory/group_vars/cassandra.yml` |
| `pki_client_name is "...". It must match ...` | The name of the application has other characters than lowercase letters, digits, `.`, `_` and `-` |
| `These CA certificates do not exist: ...` | `pki_dir` does not point to the CA of lesson 8 |
| `keytool (keytool, pki_keytool_path) was not found on cass-01` | Java is missing on `cass-01` |
| `cqlsh` reports `certificate verify failed` | `certfile` in `cqlshrc` does not point to `ca.pem` of the application |
| `cqlsh` reports a connection error that names `10.0.0.21:9042` | The application host cannot reach port 9042. Check the firewall rules |
| `cqlsh` reports `Bad credentials` | The password of `orders_app` differs from the encrypted file, or `playbooks/database-logins.yml` did not run |
| `keytool` reports `keystore password was incorrect` | The password typed is not the truststore password of `orders` |

A new truststore password alone does not make the truststore again. To use a new one, delete `pki/clients/orders/truststore.sources` and run the playbook again. See [How the truststores are made](../../../roles/pki.md#how-the-truststores-are-made).

## Next

Lesson 16 of this course is [Add a node](../add-a-node/). The [course page](../cloud.md) lists all lessons.

Further reading: [`pki` role, Files for an application](../../../roles/pki.md#files-for-an-application), [`cassandra_access` role](../../../roles/cassandra_access.md)
