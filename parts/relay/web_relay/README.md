# KaraokeTool relay: setting up the web server 

The relay holds the helpers' work queue a second time, on the owner's
web site. It covers two cases: the laptop with the queue is away from
the helpers' network, or a helper only has the internet.
`parts/relay/__init__.py` describes how the program and the helpers use it.

This guide covers a first installation and doing it again after the
server was upgraded. Steps marked **(again after an upgrade)** are the
ones an upgrade of the server or of PHP usually undoes.

## The quick way: the script (SME Server 11, v1.0.84)

Fill in the server's side in **Settings > Helpers through the web site**
(the ibay, the folder in it, the mount point, the network storage and
its user) and press **Make the server files...**. Besides `index.php`,
`.htaccess` and `config.php` the program writes `.user.ini` (PHP's
limits) and `kt_server_setup.sh`. Copy the folder to the server and run,
as root, from that folder:

```
bash kt_server_setup.sh            # check and put right
bash kt_server_setup.sh --check    # only check
```

It does steps 1 and 3 below by itself and keeps them right after a
restart or an upgrade: a systemd mount of the network storage with a
credentials file only root reads (it asks the password the first time),
the data and store folders for the web user, the ibay (made when it is
missing) with PHP 8.1 or later and the storage in its `PHPBaseDir`,
`AllowOverride All` for the folder through a custom template, the web
files (kept in `/usr/local/share/kt_relay` and put back when the web
folder was emptied) and `kt-relay-check.service`, which runs the script
at every start (`/var/log/kt_relay_setup.log`). It ends with a check
that the site answers. Steps 2, 4 and 5 stay as below.

## Before an upgrade of the server: keep the keys

In **Settings > Helpers through the web site**, press **Keep the keys**.
The program writes `config/relay_backups/relay_keys_<moment>.json` with
this computer's key, the address, the helper key of the share, and the
keys of every helper made on the page. For those it stores the hash and
the name, which is enough to put them back; the helpers keep their keys
themselves. The file holds the main key in plain text, so it stays on
this computer.

After the upgrade, once the site answers again (steps 1-4), press **Put
the keys back**. Helpers the site does not know any more are added
again; nothing is removed. If the data folder on the network storage
survived the upgrade, the keys are still there (`keys.json`) and this
step adds nothing.

## 0. What the server needs

* **PHP 8.1 or newer.** `index.php` uses `never` and `mixed`. Check with
  `php -v`. The extensions `json` and `hash` are needed; they are in
  every normal PHP.
* **HTTPS.** The key travels in a header (`X-KT-Key`) and, from the
  browser, in a cookie.
* **Upload limits.** The program sends pieces of 1 MB and fetches pieces
  of 4 MB, so these PHP settings are enough:
  `upload_max_filesize` and `post_max_size` at least `8M`, and
  `max_execution_time` at least `120`. **(again after an upgrade)**
* **Writable storage for the data.** Put it outside the web folder,
  for example network storage mounted with CIFS.

## 1. The storage **(again after an upgrade)**

1. Mount the network storage at `/mnt/kt_nas` so the web user can
   write to it. On SME you can do this with an fstab line or a custom
   template. Check with `ls /mnt/kt_nas` after a reboot.
2. Make the data folder once: `mkdir -p /mnt/kt_nas/kt_relay`, owned by
   the web user, for example
   `chown -R www:www /mnt/kt_nas/kt_relay`.
3. The store of separations and transcriptions lives beside it in
   `/mnt/kt_nas/KT_overflow`, unless you name another folder in the
   settings.
4. Let PHP reach those folders. On SME the `PHPBaseDir` of the ibay
   must include `/mnt/kt_nas`:
   ```
   db accounts setprop <ibay> PHPBaseDir /home/e-smith/files/ibays/<ibay>/:/mnt/kt_nas/
   signal-event ibay-modify <ibay>
   ```

## 2. The key (in the program)

In **Settings > Helpers through the web site**:

1. Press **New key** and then **Keep**. The key stays on this computer.
   Only its hash goes to the server.
2. Fill in:
   * **Address**: for example `https://<site>/karaoketool/`.
   * **Server: data folder**: `/mnt/kt_nas/kt_relay`.
   * **Server: store folder**: leave empty for `KT_overflow` beside the
     data folder.
   * The waits (the defaults are fine).
   * **Server answers**: off makes the relay answer "not found" to
     everything, without removing anything.

(Making a key by hand on the server also still works:
`php -r '$k=bin2hex(random_bytes(24)); echo $k, "\n", hash("sha256",$k), "\n";'`)

## 3. The files **(again after an upgrade, when the web folder was emptied)**

1. Press **Make the server files...** and choose an empty folder. The
   program writes `index.php`, `.htaccess` and `config.php` there.
2. Copy the three files to the web folder, for example
   `/home/e-smith/files/ibays/<ibay>/html/karaoketool/`.
   * `.htaccess` lets only `index.php` answer. Apache must allow it
     (`AllowOverride All` for that folder; on SME that is the ibay
     setting).
   * After a new program version, `index.php` may be new as well. Make
     the files again and copy at least `index.php`.

## 4. First visit

Press **Open the site** in the settings. It opens
`https://<site>/karaoketool/index.php?k=<key>`. The key goes into a
cookie and the page shows. Without a key every address answers "not
found", on purpose.

On the page:

* **New helper**: give a name, then download the installer and run it on
  the other computer. That helper has its own key, fetches the program
  from the relay and always works through it.
* **Key for the helpers of the share**: make one helper key on the page,
  for example named `share`, and put it in the program's settings. The
  helpers of the network share then go through the relay when the laptop
  is away.

## 5. Check

* In the program, the test **W.1** ("Helpers through the web site: a
  short trial") runs a few one-minute rounds that only web helpers take.
* The program's log says "Web site for helpers reachable again" or
  "not reachable: ...".

## Switching off

* **For a while, from the program**: untick **Use the web site for
  helpers**. The program sends nothing any more, and the helpers of the
  share stop going through the site. Helpers installed from the site
  wait.
* **On the server**: untick **Server answers**, make the files again and
  copy `config.php`. Or set `const KT_ENABLED = false;` in `config.php`
  by hand.

## What `config.php` holds

```php
const KT_DATA = '/mnt/kt_nas/kt_relay';     // the queue
const KT_MAIN_KEY_SHA256 = '<sha256 of the key>';
const KT_STORE = '/mnt/kt_nas/KT_overflow'; // optional
const KT_STALE_S = 1800;         // a claim without a beat goes back
const KT_WORKER_FRESH_S = 600;   // a helper status counts this long
const KT_ENABLED = true;         // false: nothing answers
```
