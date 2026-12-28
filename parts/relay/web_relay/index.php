<?php
/*
 * KaraokeTool relay (v1.0.63, B798).
 *
 * The work queue of the helpers once more, reachable over the internet:
 * for the times the laptop that holds the queue is away from the network
 * of the helpers, and for helpers that only have the internet. The
 * program on the laptop puts every waiting round here as well and takes
 * the answers back; a helper takes rounds here when it cannot reach the
 * laptop (or always, when it was installed from here).
 *
 * The data lives in KT_DATA (config.php), laid out as the queue on the
 * laptop: kt_work/{jobs,claimed,done,out,code,files,workers},
 * kt_data/..., releases/ (the program for helpers), logs/helpers/.
 *
 * Every request needs a key (header X-KT-Key, or the cookie the page
 * sets): the main computer's (config.php) or a helper's (keys.json,
 * made on the page). Without a valid key everything answers 404 - but
 * (v1.0.223, the owner) the page itself, opened without any code, shows
 * the songs in numbers (public_page; kt_data/site_stats.json).
 */
declare(strict_types=1);

require __DIR__ . '/config.php';

// v1.0.75: config.php may set these (the program's settings make it)
if (!defined('KT_STALE_S')) {
    define('KT_STALE_S', 1800);    // a claim without a beat this long goes back
}
if (!defined('KT_WORKER_FRESH_S')) {
    define('KT_WORKER_FRESH_S', 600);  // a worker status younger than this counts
}
const KT_PREFIXES = ['kt_work/', 'kt_data/', 'releases/', 'logs/', 'store/'];
// v1.0.66: the store of separations and transcriptions on the same
// network storage, for helpers that only have the internet (paths
// 'store/...'). config.php may name it; else KT_overflow beside KT_DATA.
if (!defined('KT_STORE')) {
    define('KT_STORE', dirname(KT_DATA) . '/KT_overflow');
}
const KT_STORE_KINDS = ['separations/', 'transcriptions/', 'pieces/'];
const KT_RELEASE = 'releases/KaraokeTool.zip';
const KT_VERSION = 'releases/version.txt';

header('X-Robots-Tag: noindex, nofollow');

// v1.0.75: the relay switched off on the server (config.php): nothing
// answers, as for a request without a key.
if (defined('KT_ENABLED') && !KT_ENABLED) {
    http_response_code(404);
    exit;
}

// -- small tools ---------------------------------------------------------------

function not_found(): never
{
    http_response_code(404);
    header('Content-Type: text/html; charset=utf-8');
    echo "<!DOCTYPE html>\n<html><head><title>404 Not Found</title></head>"
        . "<body><h1>Not Found</h1></body></html>\n";
    exit;
}

function fail(int $code, string $why): never
{
    http_response_code($code);
    header('Content-Type: application/json');
    echo json_encode(['error' => $why]);
    exit;
}

function answer(mixed $data): never
{
    header('Content-Type: application/json');
    header('Cache-Control: no-store');
    echo json_encode($data, JSON_UNESCAPED_SLASHES);
    exit;
}

function data_path(string $relative): string
{
    if (str_starts_with($relative . '/', 'store/')) {
        return KT_STORE . substr($relative, strlen('store'));
    }
    return KT_DATA . '/' . $relative;
}

function read_json(string $file): mixed
{
    if (!is_file($file)) {
        return null;
    }
    $text = @file_get_contents($file);
    if ($text === false) {
        return null;
    }
    return json_decode($text, true);
}

function ensure_dir(string $dir): void
{
    if (!is_dir($dir)) {
        @mkdir($dir, 0770, true);
    }
}

// v1.0.102: why a file could not be written - most often the network
// storage of the server that is no longer mounted (after a restart of it)
function write_trouble(): string
{
    $data = defined('KT_DATA') ? KT_DATA : '';
    if ($data !== '' && !@is_writable($data)) {
        return 'storage not mounted or not writable';
    }
    return 'cannot write';
}

function write_atomic(string $file, string $text): void
{
    ensure_dir(dirname($file));
    $spare = $file . '.' . getmypid() . '.' . bin2hex(random_bytes(4)) . '.tmp';
    if (@file_put_contents($spare, $text) === false) {
        fail(500, write_trouble());
    }
    if (!@rename($spare, $file)) {
        // a network disk that does not replace on rename
        @unlink($file);
        if (!@rename($spare, $file)) {
            @unlink($spare);
            fail(500, 'cannot replace');
        }
    }
}

function write_json(string $file, mixed $data): void
{
    write_atomic($file, json_encode($data, JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT));
}

function body_json(): array
{
    $data = json_decode((string) file_get_contents('php://input'), true);
    return is_array($data) ? $data : [];
}

function safe_id(string $id): string
{
    if (!preg_match('/^[A-Za-z0-9_.-]{1,120}$/', $id) || str_contains($id, '..')) {
        fail(400, 'id');
    }
    return $id;
}

function clean_path(string $path): string
{
    $path = ltrim(str_replace('\\', '/', $path), '/');
    if ($path === '' || str_contains($path, '..') || str_contains($path, "\0")
        || str_contains($path, '//')) {
        fail(400, 'path');
    }
    foreach (KT_PREFIXES as $prefix) {
        if (str_starts_with($path . '/', $prefix)) {
            return rtrim($path, '/');
        }
    }
    fail(403, 'path');
}

function remove_tree(string $path): void
{
    if (is_dir($path) && !is_link($path)) {
        foreach (scandir($path) ?: [] as $name) {
            if ($name !== '.' && $name !== '..') {
                remove_tree($path . '/' . $name);
            }
        }
        @rmdir($path);
    } elseif (file_exists($path) || is_link($path)) {
        @unlink($path);
    }
}

// -- who asks -----------------------------------------------------------------------

function keys(): array
{
    $found = read_json(data_path('keys.json'));
    return is_array($found) ? $found : [];
}

function who(): ?array
{
    $key = $_SERVER['HTTP_X_KT_KEY'] ?? ($_GET['k'] ?? ($_COOKIE['kt_key'] ?? ''));
    $key = trim((string) $key);
    if ($key === '') {
        return null;
    }
    $hash = hash('sha256', $key);
    if (hash_equals(KT_MAIN_KEY_SHA256, $hash)) {
        sweep_lost_keys();
        return ['name' => 'main', 'role' => 'main', 'key' => $key];
    }
    // v1.0.147 (the owner): the short code of the users' link - only the
    // installation of a web helper
    $invite = read_json(data_path('invite.json'));
    if (is_array($invite) && !empty($invite['hash']) && hash_equals((string) $invite['hash'], $hash)) {
        return ['name' => 'invite', 'role' => 'invite', 'key' => $key];
    }
    $known = keys();
    if (isset($known[$hash]) && empty($known[$hash]['revoked'])) {
        note_seen($known, $hash);
        return ['name' => (string) $known[$hash]['name'], 'role' => 'helper',
                'key' => $key, 'hash' => $hash];
    }
    return null;
}

// v1.0.144 (the owner: a web helper not seen for three weeks is gone,
// with its key): at most once an hour, when the main computer asks, the
// keys not used for that long are revoked. Coming back is a new key only;
// the helper's installation stays as it is.
const KT_KEY_LOST_S = 21 * 24 * 3600;

function sweep_lost_keys(): void
{
    $mark = data_path('keys_swept');
    $now = time();
    if (is_file($mark) && $now - (int) filemtime($mark) < 3600) {
        return;
    }
    @touch($mark);
    $known = keys();
    $changed = false;
    foreach ($known as $hash => $entry) {
        if (!empty($entry['revoked'])) {
            continue;
        }
        $last = (int) ($entry['seen'] ?? 0);
        if ($last === 0) {
            $last = (int) strtotime((string) ($entry['made'] ?? ''));
        }
        if ($last > 0 && $now - $last > KT_KEY_LOST_S) {
            $known[$hash]['revoked'] = true;
            $known[$hash]['lost'] = date('Y-m-d H:i');
            $changed = true;
        }
    }
    if ($changed) {
        write_json(data_path('keys.json'), $known);
    }
}

// v1.0.104: when a key was used last (at most every 10 minutes written),
// so that duplicate keys of one helper can be told apart: the one in use
// stays, the others can go
function note_seen(array $known, string $hash): void
{
    $now = time();
    if ($now - (int) ($known[$hash]['seen'] ?? 0) < 600) {
        return;
    }
    $known[$hash]['seen'] = $now;
    @file_put_contents(data_path('keys.json'),
        json_encode($known, JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT), LOCK_EX);
}

/** The hashes of the keys that are a copy of another key of the same name
 *  (not revoked): all but the one used last (else the newest). */
function duplicate_keys(array $known): array
{
    $byName = [];
    foreach ($known as $hash => $entry) {
        if (empty($entry['revoked'])) {
            $byName[(string) ($entry['name'] ?? '')][] = $hash;
        }
    }
    $extra = [];
    foreach ($byName as $hashes) {
        if (count($hashes) < 2) {
            continue;
        }
        usort($hashes, fn($a, $b) =>
            [(int) ($known[$b]['seen'] ?? 0), (string) ($known[$b]['made'] ?? '')]
            <=> [(int) ($known[$a]['seen'] ?? 0), (string) ($known[$a]['made'] ?? '')]);
        array_shift($hashes);
        $extra = array_merge($extra, $hashes);
    }
    return $extra;
}

function may_write(array $me, string $path): bool
{
    if ($me['role'] === 'main') {
        return true;
    }
    if (str_starts_with($path, 'store/')) {
        // v1.0.66: a helper adds what it made to the store - never
        // over a file that is there already
        foreach (KT_STORE_KINDS as $kind) {
            if (str_starts_with($path, 'store/' . $kind)) {
                return !is_file(data_path($path));
            }
        }
        return false;
    }
    return str_starts_with($path, 'kt_work/out/')
        || str_starts_with($path, 'kt_work/workers/')
        || str_starts_with($path, 'kt_work/helpers/')
        || str_starts_with($path, 'logs/helpers/');
}

// -- the queue ------------------------------------------------------------------------

function queue_dir(string $name): string
{
    $dir = data_path('kt_work/' . $name);
    ensure_dir($dir);
    return $dir;
}

/** Claims nobody beat for KT_STALE_S go back to the waiting rounds. */
function tend(): void
{
    $claimed = queue_dir('claimed');
    $jobs = queue_dir('jobs');
    $now = time();
    foreach (glob($claimed . '/*.json') ?: [] as $file) {
        $id = basename($file, '.json');
        $alive = $claimed . '/' . $id . '.alive';
        $moment = is_file($alive) ? (int) filemtime($alive) : (int) filemtime($file);
        if ($now - $moment < KT_STALE_S) {
            continue;
        }
        if (is_file($claimed . '/' . $id . '.answered')) {
            @unlink($file);
        } else {
            @rename($file, $jobs . '/' . $id . '.json');
        }
        @unlink($alive);
        @unlink($claimed . '/' . $id . '.answered');
    }
}

function action_take(array $me): never
{
    $in = body_json();
    $id = safe_id((string) ($in['id'] ?? ''));
    $token = (string) ($in['token'] ?? '');
    $worker = (string) ($in['worker'] ?? $me['name']);
    tend();
    $from = queue_dir('jobs') . '/' . $id . '.json';
    $to = queue_dir('claimed') . '/' . $id . '.json';
    if (is_file($to) || !@rename($from, $to)) {
        answer(['taken' => false]);
    }
    $job = read_json($to);
    if (!is_array($job)) {
        answer(['taken' => false]);
    }
    $job['tries'] = (int) ($job['tries'] ?? 0) + 1;
    $job['token'] = $token;
    write_json($to, $job);
    write_json(queue_dir('claimed') . '/' . $id . '.alive',
        ['worker' => $worker, 'beat' => 0, 'token' => $token, 'relay' => true]);
    answer(['taken' => true, 'job' => $job]);
}

function own_claim(string $id, string $token): bool
{
    $alive = read_json(queue_dir('claimed') . '/' . $id . '.alive');
    return is_array($alive) && (string) ($alive['token'] ?? '') === $token;
}

function action_beat(array $me): never
{
    $in = body_json();
    $id = safe_id((string) ($in['id'] ?? ''));
    $token = (string) ($in['token'] ?? '');
    $claimed = queue_dir('claimed');
    if (!is_file($claimed . '/' . $id . '.json') || !own_claim($id, $token)) {
        answer(['lost' => true, 'answered' => true]);
    }
    write_json($claimed . '/' . $id . '.alive',
        ['worker' => (string) ($in['worker'] ?? $me['name']),
         'beat' => (int) ($in['count'] ?? 0), 'token' => $token, 'relay' => true]);
    answer(['lost' => false, 'answered' => is_file($claimed . '/' . $id . '.answered')]);
}

function action_release(array $me): never
{
    $in = body_json();
    $id = safe_id((string) ($in['id'] ?? ''));
    $token = (string) ($in['token'] ?? '');
    $claimed = queue_dir('claimed');
    if (!own_claim($id, $token)) {
        answer(['released' => false]);
    }
    $file = $claimed . '/' . $id . '.json';
    if (is_file($claimed . '/' . $id . '.answered')) {
        @unlink($file);
    } else {
        $job = read_json($file);
        if (is_array($job) && empty($in['count_try'])) {
            $job['tries'] = max(0, (int) ($job['tries'] ?? 1) - 1);
            write_json($file, $job);
        }
        @rename($file, queue_dir('jobs') . '/' . $id . '.json');
    }
    @unlink($claimed . '/' . $id . '.alive');
    @unlink($claimed . '/' . $id . '.answered');
    answer(['released' => true]);
}

function action_finish(array $me): never
{
    $in = body_json();
    $id = safe_id((string) ($in['id'] ?? ''));
    $token = (string) ($in['token'] ?? '');
    $record = $in['record'] ?? null;
    if (!is_array($record)) {
        fail(400, 'record');
    }
    $claimed = queue_dir('claimed');
    $owned = own_claim($id, $token);
    if (is_file($claimed . '/' . $id . '.answered') && $owned) {
        // the round was done elsewhere meanwhile: this answer is not needed
        foreach (['.json', '.alive', '.answered'] as $end) {
            @unlink($claimed . '/' . $id . $end);
        }
        answer(['kept' => false]);
    }
    write_json(queue_dir('done') . '/' . $id . '.json', $record);
    if ($owned) {
        foreach (['.json', '.alive', '.answered'] as $end) {
            @unlink($claimed . '/' . $id . $end);
        }
    }
    answer(['kept' => true]);
}

function action_answered(): never
{
    $id = safe_id((string) ($_GET['id'] ?? ''));
    answer(['answered' => is_file(queue_dir('claimed') . '/' . $id . '.answered')]);
}

function action_claims(): never
{
    tend();
    $claimed = queue_dir('claimed');
    $out = [];
    foreach (glob($claimed . '/*.json') ?: [] as $file) {
        $id = basename($file, '.json');
        $alive = read_json($claimed . '/' . $id . '.alive');
        $out[$id] = ['worker' => is_array($alive) ? ($alive['worker'] ?? '') : '',
                     'beat' => is_array($alive) ? ($alive['beat'] ?? 0) : 0,
                     'answered' => is_file($claimed . '/' . $id . '.answered')];
    }
    answer($out);
}

function workers(): array
{
    $out = [];
    $now = time();
    foreach (glob(queue_dir('workers') . '/*.json') ?: [] as $file) {
        if ($now - (int) filemtime($file) > KT_WORKER_FRESH_S) {
            continue;
        }
        $status = read_json($file);
        if (is_array($status)) {
            $out[] = $status;
        }
    }
    return $out;
}

// -- files ------------------------------------------------------------------------------

/** The SHA-256 of a file, kept beside it while the file stays as it is. */
function file_hash(string $file): string
{
    $side = $file . '.sha256';
    clearstatcache(true, $file);
    $stamp = filesize($file) . ':' . filemtime($file);
    $kept = is_file($side) ? explode(' ', trim((string) @file_get_contents($side))) : [];
    if (count($kept) === 2 && $kept[1] === $stamp) {
        return $kept[0];
    }
    $hash = (string) hash_file('sha256', $file);
    @file_put_contents($side, $hash . ' ' . $stamp);
    return $hash;
}

function hidden(string $name): bool
{
    return str_ends_with($name, '.tmp') || str_ends_with($name, '.part')
        || str_ends_with($name, '.sha256');
}

function action_hash(): never
{
    $path = clean_path((string) ($_GET['path'] ?? ''));
    $file = data_path($path);
    if (!is_file($file)) {
        fail(404, 'missing');
    }
    answer(['sha256' => file_hash($file), 'size' => filesize($file)]);
}

function action_list(): never
{
    $path = clean_path((string) ($_GET['path'] ?? ''));
    if (str_starts_with($path . '/', 'kt_work/jobs/')) {
        tend();
    }
    $dir = data_path($path);
    $out = [];
    foreach (is_dir($dir) ? (scandir($dir) ?: []) : [] as $name) {
        if ($name === '.' || $name === '..' || hidden($name)) {
            continue;
        }
        $full = $dir . '/' . $name;
        $out[] = ['name' => $name, 'dir' => is_dir($full),
                  'size' => is_file($full) ? filesize($full) : 0,
                  'mtime' => (int) @filemtime($full)];
    }
    answer($out);
}

function action_tree(): never
{
    $path = clean_path((string) ($_GET['path'] ?? ''));
    $base = data_path($path);
    $out = [];
    if (is_file($base)) {
        $out[] = ['path' => $path, 'size' => filesize($base), 'mtime' => (int) filemtime($base)];
    } elseif (is_dir($base)) {
        $walk = new RecursiveIteratorIterator(
            new RecursiveDirectoryIterator($base, FilesystemIterator::SKIP_DOTS));
        foreach ($walk as $file) {
            $name = $file->getFilename();
            if (!$file->isFile() || hidden($name)) {
                continue;
            }
            $relative = $path . substr(str_replace('\\', '/', $file->getPathname()), strlen(rtrim($base, '/')));
            $out[] = ['path' => $relative, 'size' => $file->getSize(), 'mtime' => $file->getMTime()];
        }
    }
    answer($out);
}

function action_get(): never
{
    $path = clean_path((string) ($_GET['path'] ?? ''));
    $file = data_path($path);
    if (!is_file($file)) {
        fail(404, 'missing');
    }
    // v1.0.65: a piece (offset, length) for slow connections, and the
    // size and SHA-256 of the whole file to check what came
    $size = filesize($file);
    $offset = max(0, (int) ($_GET['offset'] ?? 0));
    $length = isset($_GET['length']) ? max(0, (int) $_GET['length']) : $size;
    $length = max(0, min($length, $size - $offset));
    header('Content-Type: application/octet-stream');
    header('Content-Length: ' . $length);
    header('Cache-Control: no-store');
    header('X-KT-Size: ' . $size);
    header('X-KT-SHA256: ' . file_hash($file));
    $handle = fopen($file, 'rb');
    if ($handle === false) {
        fail(500, 'cannot read');
    }
    fseek($handle, $offset);
    $left = $length;
    while ($left > 0 && !feof($handle)) {
        $piece = fread($handle, min(1048576, $left));
        if ($piece === false) {
            break;
        }
        echo $piece;
        $left -= strlen($piece);
    }
    fclose($handle);
    exit;
}

/** A file in pieces (no upload limit of PHP stands in the way). */
function action_put(array $me): never
{
    $path = clean_path((string) ($_GET['path'] ?? ''));
    if (!may_write($me, $path)) {
        fail(403, 'not yours');
    }
    $file = data_path($path);
    $part = $file . '.part';
    $offset = (int) ($_GET['offset'] ?? 0);
    ensure_dir(dirname($file));
    $chunk = (string) file_get_contents('php://input');
    if ($offset === 0) {
        if (@file_put_contents($part, $chunk) === false) {
            fail(500, write_trouble());
        }
    } else {
        clearstatcache(true, $part);
        if (!is_file($part) || filesize($part) !== $offset) {
            fail(409, 'offset');
        }
        if (@file_put_contents($part, $chunk, FILE_APPEND) === false) {
            fail(500, write_trouble());
        }
    }
    if (!empty($_GET['final'])) {
        // v1.0.65: what came must be what was sent
        $wanted = strtolower((string) ($_GET['sha256'] ?? ''));
        if ($wanted !== '' && !hash_equals($wanted, (string) hash_file('sha256', $part))) {
            @unlink($part);
            fail(409, 'hash');
        }
        if (!@rename($part, $file)) {
            @unlink($file);
            if (!@rename($part, $file)) {
                fail(500, 'cannot replace');
            }
        }
        if (isset($_GET['mtime'])) {
            @touch($file, (int) $_GET['mtime']);
        }
    }
    answer(['ok' => true]);
}

function action_delete(array $me): never
{
    if ($me['role'] !== 'main') {
        fail(403, 'main only');
    }
    $path = clean_path((string) ($_GET['path'] ?? ''));
    remove_tree(data_path($path));
    answer(['ok' => true]);
}

function action_mark(array $me): never
{
    // the main computer: this round was done elsewhere (its helper stops)
    if ($me['role'] !== 'main') {
        fail(403, 'main only');
    }
    $id = safe_id((string) ($_GET['id'] ?? ''));
    $claimed = queue_dir('claimed');
    if (is_file($claimed . '/' . $id . '.json')) {
        write_json($claimed . '/' . $id . '.answered', ['by' => 'main']);
    }
    @unlink(queue_dir('jobs') . '/' . $id . '.json');
    answer(['ok' => true]);
}

// -- the page ----------------------------------------------------------------------------

function h(mixed $text): string
{
    return htmlspecialchars((string) $text, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

function installer(string $key): string
{
    $scheme = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http';
    $url = $scheme . '://' . $_SERVER['HTTP_HOST']
        . rtrim(dirname($_SERVER['SCRIPT_NAME']), '/') . '/';
    $lines = [
        '@echo off',
        'rem KaraokeTool helper, installed from the web (it always works through the web).',
        'setlocal',
        'set "KT_URL=' . $url . '"',
        'set "KT_KEY=' . $key . '"',
        'set "HOME_DIR=%LOCALAPPDATA%\\KaraokeToolHelper"',
        'if not exist "%HOME_DIR%" mkdir "%HOME_DIR%"',
        // v1.0.85: a helper that is there already keeps its old site as a
        // backup (the helper offers it again under its settings)
        'if exist "%HOME_DIR%\\relay.json" powershell -NoProfile -Command "Copy-Item -LiteralPath \'%HOME_DIR%\\relay.json\' -Destination (\'%HOME_DIR%\\relay.json.backup_\' + (Get-Date -Format \'yyyyMMdd_HHmmss\'))"',
        '> "%HOME_DIR%\\relay.json" echo {"url": "%KT_URL%", "key": "%KT_KEY%", "always": true}',
        // v1.0.144 (the owner): a helper that is here already only gets
        // the new key and starts again; the rest stays as it is
        'if exist "%HOME_DIR%\\app\\tools\\helper.py" if exist "%HOME_DIR%\\app\\venv\\Scripts\\pythonw.exe" goto key_only',
        'echo Fetching the program from %KT_URL% ...',
        'powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference=\'Stop\'; '
            . 'Invoke-WebRequest -UseBasicParsing -Headers @{\'X-KT-Key\'=\'%KT_KEY%\'} '
            . '-Uri \'%KT_URL%index.php?a=fetch_script\' -OutFile \'%HOME_DIR%\\fetch_release.ps1\'"',
        'if errorlevel 1 goto failed',
        'powershell -NoProfile -ExecutionPolicy Bypass -File "%HOME_DIR%\\fetch_release.ps1" '
            . '-Url "%KT_URL%" -Key "%KT_KEY%" -Folder "%HOME_DIR%"',
        'if errorlevel 1 goto failed',
        'call "%HOME_DIR%\\web_src\\KaraokeTool\\helper\\install_helper.bat"',
        'exit /b 0',
        ':key_only',
        'echo The helper is here already: only the new key is set.',
        // v1.0.286 (the owner: a new installation took itself off again
        // with an old "remove after stopping"): what its window asked
        // last time goes
        'for %%F in (remove.flag stop_now.flag stop_after_current.flag stop_before.json) do del "%HOME_DIR%\\%%F" >nul 2>nul',
        'start "" "%HOME_DIR%\\app\\venv\\Scripts\\pythonw.exe" "%HOME_DIR%\\app\\tools\\helper.py" --start',
        'exit /b 0',
        ':failed',
        'echo Could not fetch the program from %KT_URL%.',
        'pause',
        'exit /b 1',
        '',
    ];
    return implode("\r\n", $lines);
}

/** v1.0.134: the installer for a helper on Linux (processor only). */
function installer_sh(string $key): string
{
    $scheme = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http';
    $url = $scheme . '://' . $_SERVER['HTTP_HOST']
        . rtrim(dirname($_SERVER['SCRIPT_NAME']), '/') . '/';
    $text = <<<'SH'
#!/usr/bin/env bash
# KaraokeTool helper for Linux, installed from the web (it always works
# through the web). Run: bash this_file.sh
set -u
export KT_URL='@@URL@@'
export KT_KEY='@@KEY@@'
export KT_HOME="${KT_HOME:-$HOME/.local/share/KaraokeToolHelper}"
mkdir -p "$KT_HOME"
if [ -f "$KT_HOME/relay.json" ]; then
    cp "$KT_HOME/relay.json" "$KT_HOME/relay.json.backup_$(date +%Y%m%d_%H%M%S)"
fi
printf '{"url": "%s", "key": "%s", "always": true}\n' "$KT_URL" "$KT_KEY" > "$KT_HOME/relay.json"
if [ -x "$KT_HOME/app/venv/bin/python" ] && [ -f "$KT_HOME/app/tools/helper.py" ]; then
    # v1.0.144: here already - only the new key, then the helper again
    echo "The helper is here already: only the new key is set."
    systemctl --user restart karaoketool-helper.service 2>/dev/null \
        || nohup "$KT_HOME/app/venv/bin/python" "$KT_HOME/app/tools/helper.py" \
            --headless --lanes cpu >> "$KT_HOME/logs/helper_nohup.log" 2>&1 &
    exit 0
fi
echo "Fetching the program from $KT_URL ..."
python3 - <<'PY' || { echo "Could not fetch the program from $KT_URL."; exit 1; }
import hashlib, json, os, shutil, time, urllib.request, zipfile
url, key, home = os.environ["KT_URL"], os.environ["KT_KEY"], os.environ["KT_HOME"]
path, piece = "releases/KaraokeTool.zip", 4 * 1024 * 1024
target = os.path.join(home, "web_src.zip")
def fetch(address):
    for attempt in range(1, 11):
        try:
            request = urllib.request.Request(address, headers={"X-KT-Key": key})
            with urllib.request.urlopen(request, timeout=120) as answer:
                return answer.read()
        except OSError:
            if attempt == 10:
                raise
            print(f"The connection broke; going on in 30 seconds ({attempt} of 10)")
            time.sleep(30)
for attempt in range(1, 4):
    info = json.loads(fetch(url + "index.php?a=hash&path=" + path))
    size = int(info["size"])
    have = os.path.getsize(target) if os.path.exists(target) else 0
    if have > size:
        os.remove(target)
        have = 0
    with open(target, "ab") as out:
        while have < size:
            part = fetch(f"{url}index.php?a=get&path={path}&offset={have}&length={piece}")
            out.write(part)
            have += len(part)
            print(f"{have / 2**20:.1f} of {size / 2**20:.1f} MB")
    digest = hashlib.sha256(open(target, "rb").read()).hexdigest()
    if digest == info["sha256"]:
        folder = os.path.join(home, "web_src")
        shutil.rmtree(folder, ignore_errors=True)
        zipfile.ZipFile(target).extractall(folder)
        os.remove(target)
        print("The program came whole (SHA-256 checked).")
        raise SystemExit(0)
    print(f"The program did not come whole (try {attempt} of 3); fetching it again.")
    os.remove(target)
raise SystemExit(1)
PY
exec bash "$KT_HOME/web_src/KaraokeTool/helper/install_helper.sh" /install "$KT_HOME/web_src/KaraokeTool"

SH;
    return str_replace(['@@URL@@', '@@KEY@@'], [$url, $key], $text);
}

/** The texts of the page, Dutch and English (by the browser's language). */
function tr(string $key): string
{
    static $texts = [
        'nl' => [
            'version' => 'Versie voor helpers', 'waiting' => 'wachtend', 'busy' => 'bezig',
            'done' => 'klaar (nog op te halen door het programma)',
            'program' => 'Programma', 'program_busy' => 'bezig met', 'program_idle' => 'rust',
            'program_seen' => 'laatst gezien',
            'helpers' => 'Helpers', 'helper' => 'Helper', 'state' => 'Status', 'round' => 'Ronde',
            'since' => 'Sinds', 'retries' => 'Opnieuw gehaald/gebracht', 'running' => 'Bezig', 'last_beat' => 'Laatste teken',
            'start' => 'Tests starten', 'codes' => 'Tests (bijv. 1.5.16, 1.5.22)',
            'remeasure' => 'Opnieuw meten', 'local' => 'Hoofd-pc rekent zelf mee',
            'start_button' => 'Starten (het programma pakt het op)',
            'start_noted' => 'Gevraagd; het programma start de tests als het vrij is.',
            'new_helper' => 'Nieuwe helper', 'name' => 'Naam',
            'invite_title' => 'KaraokeTool-helper installeren',
            'invite_text' => 'Geef je computer een naam, kies Windows of Linux en download de installatie. Start die daarna op de computer die mee moet rekenen.',
            'invite_link' => 'Gebruikerslink', 'invite_about' => 'Een korte link waarmee anderen alleen een webhelper kunnen installeren.',
            'invite_none' => 'Nog geen gebruikerslink.', 'invite_new' => 'Nieuwe gebruikerslink (de oude werkt dan niet meer)',
            'invite_made' => 'Nieuwe gebruikerslink (alleen nu te zien, bewaar hem):',
            'linux_note' => 'alleen processor; bash bestand.sh',
            'new_button' => 'Sleutel maken en installer downloaden',
            'new_note' => 'De installer bevat een eigen sleutel; een helper die zo is geïnstalleerd werkt altijd via deze site.',
            'keys' => 'Sleutels', 'kate' => 'Kate: klanten, koppelcodes en aanvragen', 'made' => 'Gemaakt', 'revoked' => 'ingetrokken', 'revoke' => 'Intrekken',
            'revoked_note' => 'Sleutel ingetrokken.',
            'last_used' => 'Laatst gebruikt', 'copy' => 'dubbel',
            'dedupe_button' => 'Dubbele sleutels opruimen',
            'dedupe_ask' => 'Per helper blijft de laatst gebruikte sleutel; de andere worden ingetrokken. Doorgaan?',
            'dedupe_note' => '%d dubbele sleutels ingetrokken.',
            'stop' => 'Stoppen', 'stop_button' => 'Helpers laten stoppen als er niets meer te doen is',
            'stop_note' => 'De helpers stoppen als er niets meer te doen is.',
        ],
        'en' => [
            'version' => 'Version for helpers', 'waiting' => 'waiting', 'busy' => 'running',
            'done' => 'done (still to be fetched by the program)',
            'program' => 'Program', 'program_busy' => 'running', 'program_idle' => 'idle',
            'program_seen' => 'last seen',
            'helpers' => 'Helpers', 'helper' => 'Helper', 'state' => 'State', 'round' => 'Round',
            'since' => 'Since', 'retries' => 'Fetched/sent again', 'running' => 'Running', 'last_beat' => 'Last sign',
            'start' => 'Start tests', 'codes' => 'Tests (e.g. 1.5.16, 1.5.22)',
            'remeasure' => 'Measure again', 'local' => 'The main computer computes along',
            'start_button' => 'Start (the program picks it up)',
            'start_noted' => 'Asked; the program starts the tests when it is free.',
            'new_helper' => 'New helper', 'name' => 'Name',
            'invite_title' => 'Install a KaraokeTool helper',
            'invite_text' => 'Give your computer a name, choose Windows or Linux and download the installation. Then run it on the computer that is to help.',
            'invite_link' => 'Users\' link', 'invite_about' => 'A short link with which others can only install a web helper.',
            'invite_none' => 'No users\' link yet.', 'invite_new' => 'New users\' link (the old one stops working)',
            'invite_made' => 'New users\' link (shown only now, keep it):',
            'linux_note' => 'processor only; bash file.sh',
            'new_button' => 'Make a key and download the installer',
            'new_note' => 'The installer holds a key of its own; a helper installed this way always works through this site.',
            'keys' => 'Keys', 'kate' => 'Kate: customers, coupling codes and requests', 'made' => 'Made', 'revoked' => 'revoked', 'revoke' => 'Revoke',
            'revoked_note' => 'Key revoked.',
            'last_used' => 'Last used', 'copy' => 'duplicate',
            'dedupe_button' => 'Remove duplicate keys',
            'dedupe_ask' => 'Per helper the key used last stays; the others are revoked. Go on?',
            'dedupe_note' => '%d duplicate keys revoked.',
            'stop' => 'Stop', 'stop_button' => 'Let the helpers stop when nothing is left',
            'stop_note' => 'The helpers stop when nothing is left.',
        ],
    ];
    $language = str_starts_with(strtolower((string) ($_SERVER['HTTP_ACCEPT_LANGUAGE'] ?? '')), 'nl') ? 'nl' : 'en';
    return $texts[$language][$key] ?? $texts['en'][$key] ?? $key;
}

/** The installer's download: in pieces, resumed after a break, checked by
 *  its SHA-256 (v1.0.65; for slow connections far away). */
function fetch_script(): string
{
    return <<<'PS1'
param([string]$Url, [string]$Key, [string]$Folder)
$ErrorActionPreference = 'Stop'
$headers = @{ 'X-KT-Key' = $Key }
$path = 'releases/KaraokeTool.zip'
$zip = Join-Path $Folder 'web_src.zip'
$piece = 4MB

function Fetch([string]$address) {
    for ($try = 1; $try -le 10; $try++) {
        try {
            return Invoke-WebRequest -UseBasicParsing -Headers $headers -Uri $address
        } catch {
            if ($try -eq 10) { throw }
            Write-Host ('The connection broke; going on in 30 seconds (' + $try + ' of 10)')
            Start-Sleep -Seconds 30
        }
    }
}

for ($round = 1; $round -le 3; $round++) {
    $info = (Fetch ($Url + 'index.php?a=hash&path=' + $path)).Content | ConvertFrom-Json
    $size = [int64]$info.size
    $have = 0
    if (Test-Path $zip) { $have = (Get-Item $zip).Length }
    if ($have -gt $size) { Remove-Item $zip; $have = 0 }
    while ($have -lt $size) {
        $part = Fetch ($Url + 'index.php?a=get&path=' + $path + '&offset=' + $have + '&length=' + $piece)
        $bytes = [byte[]]$part.Content
        $stream = [System.IO.File]::Open($zip, 'Append')
        $stream.Write($bytes, 0, $bytes.Length)
        $stream.Close()
        $have += $bytes.Length
        Write-Host ('{0:N1} of {1:N1} MB' -f ($have / 1MB), ($size / 1MB))
    }
    $got = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLower()
    if ($got -eq $info.sha256) {
        $target = Join-Path $Folder 'web_src'
        if (Test-Path $target) { Remove-Item -Recurse -Force $target }
        Expand-Archive -Path $zip -DestinationPath $target -Force
        Remove-Item $zip
        Write-Host 'The program came whole (SHA-256 checked).'
        exit 0
    }
    Write-Host ('The program did not come whole (try ' + $round + ' of 3); fetching it again.')
    Remove-Item $zip
}
exit 1
PS1;
}

/** A new helper key and its installer as a download (the main page and,
 *  v1.0.147, the users' page). */
function helper_download(): never
{
    $known = keys();
    $name = preg_replace('/[^A-Za-z0-9_-]/', '', (string) ($_POST['name'] ?? '')) ?: 'helper';
    $key = bin2hex(random_bytes(24));
    $known[hash('sha256', $key)] = ['name' => $name, 'role' => 'helper',
                                    'made' => date('Y-m-d H:i'), 'revoked' => false];
    write_json(data_path('keys.json'), $known);
    header('Content-Type: application/octet-stream');
    // v1.0.134: or the installer for Linux
    if (($_POST['os'] ?? '') === 'linux') {
        header('Content-Disposition: attachment; filename="install_karaoketool_helper_' . $name . '.sh"');
        echo installer_sh($key);
        exit;
    }
    header('Content-Disposition: attachment; filename="install_karaoketool_helper_' . $name . '.bat"');
    echo installer($key);
    exit;
}

/** v1.0.147: a new code for the users' link (12 characters); the old one
 *  stops working. */
function new_invite(): string
{
    $letters = 'abcdefghijkmnpqrstuvwxyz23456789';
    $code = '';
    for ($i = 0; $i < 12; $i++) {
        $code .= $letters[random_int(0, strlen($letters) - 1)];
    }
    write_json(data_path('invite.json'), ['hash' => hash('sha256', $code), 'made' => date('Y-m-d H:i')]);
    return $code;
}

function invite_link(string $code): string
{
    $scheme = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http';
    return $scheme . '://' . $_SERVER['HTTP_HOST'] . rtrim(dirname($_SERVER['SCRIPT_NAME']), '/') . '/?k=' . $code;
}

/** v1.0.147 (the owner): the users' page - only a web helper installed. */
function invite_page(): never
{
    if ($_SERVER['REQUEST_METHOD'] === 'POST' && ($_POST['do'] ?? '') === 'new_helper') {
        helper_download();
    }
    header('Content-Type: text/html; charset=utf-8');
    echo '<!DOCTYPE html><html><head><meta charset="utf-8">'
        . '<meta name="viewport" content="width=device-width, initial-scale=1">'
        . '<meta name="robots" content="noindex, nofollow"><title>KaraokeTool helper</title>'
        . '<style>body{font-family:sans-serif;margin:16px;max-width:640px}</style></head><body>'
        . '<h1>' . h(tr('invite_title')) . '</h1><p>' . h(tr('invite_text')) . '</p>'
        . '<form method="post"><input type="hidden" name="do" value="new_helper">'
        . h(tr('name')) . ': <input name="name" required pattern="[A-Za-z0-9_-]+"> '
        . '<select name="os"><option value="windows">Windows</option>'
        . '<option value="linux">Linux (' . h(tr('linux_note')) . ')</option></select> '
        . '<button>' . h(tr('new_button')) . '</button></form><p>' . h(tr('new_note')) . '</p>'
        . '</body></html>';
    exit;
}

function page(array $me): never
{
    if ($me['role'] === 'invite') {
        invite_page();
    }
    if ($me['role'] !== 'main') {
        not_found();
    }
    $note = '';
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $what = (string) ($_POST['do'] ?? '');
        $known = keys();
        if ($what === 'new_helper') {
            helper_download();
        }
        if ($what === 'new_invite') {
            $note = tr('invite_made') . ' ' . invite_link(new_invite());
        }
        if ($what === 'revoke' && isset($known[(string) ($_POST['hash'] ?? '')])) {
            $known[(string) $_POST['hash']]['revoked'] = true;
            write_json(data_path('keys.json'), $known);
            $note = tr('revoked_note');
        }
        if ($what === 'dedupe_keys' && !empty($_POST['confirm'])) {
            $gone = duplicate_keys($known);
            foreach ($gone as $hash) {
                $known[$hash]['revoked'] = true;
            }
            write_json(data_path('keys.json'), $known);
            $note = str_replace('%d', (string) count($gone), tr('dedupe_note'));
        }
        if ($what === 'stop_helpers') {
            write_json(data_path('kt_work/stop_helpers.json'), ['at' => time()]);
            $note = tr('stop_note');
        }
        if ($what === 'start') {
            $codes = array_values(array_filter(array_map('trim',
                preg_split('/[\s,;]+/', (string) ($_POST['codes'] ?? '')) ?: []),
                fn($code) => (bool) preg_match('/^[A-Za-z0-9.]{1,12}$/', $code)));
            if ($codes) {
                write_json(data_path('kt_work/commands/start.json'),
                    ['tests' => $codes, 'scope' => 'all', 'remeasure' => !empty($_POST['remeasure']),
                     'local' => !empty($_POST['local'])]);
                $note = tr('start_noted');
            }
        }
    }
    $count = fn(string $dir, string $pattern) => count(glob(queue_dir($dir) . '/' . $pattern) ?: []);
    $version = is_file(data_path(KT_VERSION)) ? trim((string) file_get_contents(data_path(KT_VERSION))) : '-';
    $program = read_json(data_path('kt_work/commands/status.json'));
    header('Content-Type: text/html; charset=utf-8');
    echo '<!DOCTYPE html><html><head><meta charset="utf-8">'
        . '<meta name="viewport" content="width=device-width, initial-scale=1">'
        . '<meta name="robots" content="noindex, nofollow"><title>KaraokeTool</title>'
        . '<style>body{font-family:sans-serif;margin:16px;max-width:960px}'
        . 'table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;'
        . 'padding:4px 6px;text-align:left}th{background:#eee}.n{color:#060}</style></head><body>';
    echo '<h1>KaraokeTool</h1>';
    if ($note !== '') {
        echo '<p class="n">' . h($note) . '</p>';
    }
    // v1.0.339: the customers of the karaoke player
    if (is_file(__DIR__ . '/kate/index.php')) {
        echo '<p><a href="kate/?beheer"><b>' . h(tr('kate')) . '</b></a></p>';
    }
    echo '<p>' . h(tr('version')) . ': <b>' . h($version) . '</b> &middot; ' . h(tr('waiting')) . ': <b>'
        . $count('jobs', '*.json') . '</b> &middot; ' . h(tr('busy')) . ': <b>' . $count('claimed', '*.json')
        . '</b> &middot; ' . h(tr('done')) . ': <b>' . $count('done', '*.json') . '</b></p>';
    if (is_array($program)) {
        echo '<p>' . h(tr('program')) . ' ' . h($program['version'] ?? '') . ': '
            . (empty($program['busy']) ? h(tr('program_idle'))
               : h(tr('program_busy')) . ' ' . h(implode(', ', (array) ($program['tests'] ?? []))))
            . ' &middot; ' . h(tr('program_seen')) . ' ' . h($program['at'] ?? '') . '</p>';
    }
    echo '<h2>' . h(tr('helpers')) . '</h2><table><tr><th>' . h(tr('helper')) . '</th><th>' . h(tr('state'))
        . '</th><th>' . h(tr('version')) . '</th><th>' . h(tr('round')) . '</th><th>' . h(tr('since'))
        . '</th><th>' . h(tr('retries')) . '</th></tr>';
    foreach (workers() as $status) {
        $since = isset($status['since']) && is_numeric($status['since']) ? date('H:i', (int) $status['since']) : '';
        echo '<tr><td>' . h($status['worker'] ?? '') . '</td><td>' . h($status['state'] ?? '')
            . '</td><td>' . h($status['version'] ?? '') . '</td><td>' . h($status['job'] ?? '')
            . '</td><td>' . h($since) . '</td><td>' . h($status['relay_retries'] ?? '') . '</td></tr>';
    }
    echo '</table>';
    echo '<h2>' . h(tr('running')) . '</h2><table><tr><th>' . h(tr('round')) . '</th><th>' . h(tr('helper'))
        . '</th><th>' . h(tr('last_beat')) . '</th></tr>';
    foreach (glob(queue_dir('claimed') . '/*.json') ?: [] as $file) {
        $id = basename($file, '.json');
        $job = read_json($file);
        $alive = queue_dir('claimed') . '/' . $id . '.alive';
        $beat = read_json($alive);
        echo '<tr><td>' . h(is_array($job) ? ($job['label'] ?? $id) : $id) . '</td><td>'
            . h(is_array($beat) ? ($beat['worker'] ?? '') : '') . '</td><td>'
            . (is_file($alive) ? h(date('H:i', (int) filemtime($alive))) : '') . '</td></tr>';
    }
    echo '</table>';
    echo '<h2>' . h(tr('start')) . '</h2><form method="post"><input type="hidden" name="do" value="start">'
        . h(tr('codes')) . ': <input name="codes" required> '
        . '<label><input type="checkbox" name="remeasure" value="1"> ' . h(tr('remeasure')) . '</label> '
        . '<label><input type="checkbox" name="local" value="1" checked> ' . h(tr('local')) . '</label> '
        . '<button>' . h(tr('start_button')) . '</button></form>';
    echo '<h2>' . h(tr('new_helper')) . '</h2><form method="post"><input type="hidden" name="do" value="new_helper">'
        . h(tr('name')) . ': <input name="name" required pattern="[A-Za-z0-9_-]+"> '
        . '<select name="os"><option value="windows">Windows</option>'
        . '<option value="linux">Linux (' . h(tr('linux_note')) . ')</option></select> '
        . '<button>' . h(tr('new_button')) . '</button></form><p>' . h(tr('new_note')) . '</p>';
    // v1.0.147: the users' link (the code itself is only shown when made)
    $invite = read_json(data_path('invite.json'));
    echo '<h2>' . h(tr('invite_link')) . '</h2><p>' . h(tr('invite_about')) . ' '
        . h(is_array($invite) && !empty($invite['made']) ? tr('made') . ': ' . $invite['made'] : tr('invite_none'))
        . '</p><form method="post"><input type="hidden" name="do" value="new_invite"><button>'
        . h(tr('invite_new')) . '</button></form>';
    $copies = duplicate_keys(keys());
    echo '<h2>' . h(tr('keys')) . '</h2><table><tr><th>' . h(tr('name')) . '</th><th>' . h(tr('made'))
        . '</th><th>' . h(tr('last_used')) . '</th><th></th></tr>';
    foreach (keys() as $hash => $entry) {
        $used = !empty($entry['seen']) ? date('Y-m-d H:i', (int) $entry['seen']) : '-';
        echo '<tr><td>' . h($entry['name'] ?? '') . (in_array($hash, $copies, true) ? ' (' . h(tr('copy')) . ')' : '')
            . '</td><td>' . h($entry['made'] ?? '') . '</td><td>' . h($used) . '</td><td>';
        if (!empty($entry['revoked'])) {
            echo h(tr('revoked'));
        } else {
            echo '<form method="post" style="margin:0"><input type="hidden" name="do" value="revoke">'
                . '<input type="hidden" name="hash" value="' . h($hash) . '"><button>' . h(tr('revoke'))
                . '</button></form>';
        }
        echo '</td></tr>';
    }
    echo '</table>';
    if ($copies) {
        echo '<form method="post" onsubmit="return confirm(\'' . h(tr('dedupe_ask')) . '\')">'
            . '<input type="hidden" name="do" value="dedupe_keys"><input type="hidden" name="confirm" value="1">'
            . '<button>' . h(tr('dedupe_button')) . ' (' . count($copies) . ')</button></form>';
    }
    echo '<h2>' . h(tr('stop')) . '</h2><form method="post"><input type="hidden" name="do" value="stop_helpers">'
        . '<button>' . h(tr('stop_button')) . '</button></form>';
    echo '</body></html>';
    exit;
}

// -- v1.0.223: the page for whoever comes without a key ------------------------------------
// The owner, 4 December: numbers and charts of the songs, without makers,
// when index.php is opened without a code. The program puts the counts in
// kt_data/site_stats.json (modules/site_stats.py); nothing here reads the
// queue, the keys or a file name.

function pt(string $key): string
{
    static $texts = [
        'nl' => [
            'title' => 'KaraokeTool - de liedjes in cijfers', 'songs' => 'liedjes', 'files' => 'bestanden',
            'artists' => 'artiesten', 'dutch' => 'Nederlandstalig', 'own_bg' => 'met eigen achtergrond',
            'at_100' => 'op 100%', 'by_kind' => 'Liedjes naar beste kwaliteit', 'files_kind' => 'Bestanden naar soort',
            'languages' => 'Talen', 'unknown' => 'taal nog onbekend', 'to_100' => 'Naar 100% per dag (30 dagen)',
            'top' => 'Artiesten met de meeste liedjes', 'now' => 'Nu aan het werk',
            'helpers' => 'computers', 'lanes' => 'banen', 'busy' => 'bezig', 'tests' => 'Lopende tests',
            'updated' => 'Bijgewerkt', 'none' => 'Nog geen cijfers - het programma zet ze hier binnen het uur neer.',
            'manage' => 'Naar het beheer',
            'about' => 'Elk liedje telt één keer, met zijn beste versie. 100% = elk woord gelezen en getimed; CD+G en karaoke-video zijn af te spelen in hun eigen kwaliteit.',
        ],
        'en' => [
            'title' => 'KaraokeTool - the songs in numbers', 'songs' => 'songs', 'files' => 'files',
            'artists' => 'artists', 'dutch' => 'in Dutch', 'own_bg' => 'with a background of our own',
            'at_100' => 'at 100%', 'by_kind' => 'Songs by best quality', 'files_kind' => 'Files by kind',
            'languages' => 'Languages', 'unknown' => 'language not known yet', 'to_100' => 'To 100% a day (30 days)',
            'top' => 'Artists with the most songs', 'now' => 'At work now',
            'helpers' => 'computers', 'lanes' => 'lanes', 'busy' => 'busy', 'tests' => 'Running tests',
            'updated' => 'Updated', 'none' => 'No numbers yet - the program puts them here within the hour.',
            'manage' => 'To the management',
            'about' => 'Every song counts once, with its best version. 100% = every word read and timed; CD+G and karaoke video play in their own quality.',
        ],
    ];
    $language = str_starts_with(strtolower((string) ($_SERVER['HTTP_ACCEPT_LANGUAGE'] ?? '')), 'nl') ? 'nl' : 'en';
    return $texts[$language][$key] ?? $texts['en'][$key] ?? $key;
}

function stat_number(mixed $value): string
{
    return number_format((int) $value, 0, ',', '.');
}

/** Horizontal bars: [[label, count], ...]. */
function stat_bars(array $rows, string $colour = '#d9a400'): string
{
    $rows = array_values(array_filter($rows, fn($row) => is_array($row) && count($row) >= 2));
    if (!$rows) {
        return '';
    }
    $most = max(1, max(array_map(fn($row) => (int) $row[1], $rows)));
    $out = '<div class="bars">';
    foreach ($rows as $row) {
        $share = round(100 * (int) $row[1] / $most, 1);
        $out .= '<div class="bar"><span class="label">' . h($row[0]) . '</span>'
            . '<span class="track"><span class="fill" style="width:' . $share . '%;background:' . $colour . '"></span></span>'
            . '<span class="count">' . stat_number($row[1]) . '</span></div>';
    }
    return $out . '</div>';
}

/** Columns a day (SVG): [[day, count], ...]. */
function stat_days(array $rows): string
{
    if (!$rows) {
        return '';
    }
    $width = 720;
    $height = 160;
    $most = max(1, max(array_map(fn($row) => (int) ($row[1] ?? 0), $rows)));
    $step = $width / count($rows);
    $out = '<svg viewBox="0 0 ' . $width . ' ' . ($height + 24) . '" class="days" role="img">';
    foreach ($rows as $n => $row) {
        $value = (int) ($row[1] ?? 0);
        $bar = $value ? max(2, $height * $value / $most) : 0;
        $x = $n * $step + 2;
        $out .= '<rect x="' . round($x, 1) . '" y="' . round($height - $bar, 1) . '" width="'
            . round($step - 4, 1) . '" height="' . round($bar, 1) . '" fill="#3f8f5a"><title>'
            . h($row[0]) . ': ' . $value . '</title></rect>';
        if ($n % 5 === 0 || $n === count($rows) - 1) {
            $out .= '<text x="' . round($x + ($step - 4) / 2, 1) . '" y="' . ($height + 16)
                . '" text-anchor="middle">' . h(substr((string) $row[0], 5)) . '</text>';
        }
    }
    return $out . '</svg>';
}

function public_page(bool $manage = false): never
{
    $stats = read_json(data_path('kt_data/site_stats.json'));
    header('Content-Type: text/html; charset=utf-8');
    header('Cache-Control: no-store');
    echo '<!DOCTYPE html><html><head><meta charset="utf-8">'
        . '<meta name="viewport" content="width=device-width, initial-scale=1">'
        . '<title>' . h(pt('title')) . '</title><style>'
        . 'body{font-family:system-ui,Segoe UI,sans-serif;margin:0;background:#f6f4ef;color:#222}'
        . 'main{max-width:960px;margin:0 auto;padding:16px}h1{font-size:1.5em;margin:8px 0 16px}'
        . 'h2{font-size:1.1em;margin:0 0 10px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin-bottom:16px}'
        . '.card{background:#fff;border-radius:10px;padding:12px;box-shadow:0 1px 3px #0001}.card b{display:block;font-size:1.6em}'
        . 'section{background:#fff;border-radius:10px;padding:14px;margin-bottom:14px;box-shadow:0 1px 3px #0001}'
        . '.bars .bar{display:grid;grid-template-columns:minmax(90px,200px) 1fr 70px;gap:8px;align-items:center;margin:4px 0}'
        . '.track{background:#eee;border-radius:4px;height:14px;display:block}.fill{display:block;height:14px;border-radius:4px}'
        . '.count{text-align:right;font-variant-numeric:tabular-nums}.label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}'
        . '.days{width:100%;height:auto}.days text{font-size:11px;fill:#666}.note{color:#666;font-size:.9em}'
        . '.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}'
        . '@media (prefers-color-scheme:dark){body{background:#1d1c1a;color:#eee}.card,section{background:#2a2926}.track{background:#3a3935}.note,.days text{color:#aaa;fill:#aaa}}'
        . '</style></head><body><main><h1>' . h(pt('title')) . '</h1>'
        // v1.0.235: who logged in with a key gets a way to the management
        . ($manage ? '<p><a href="?a=beheer">' . h(pt('manage')) . '</a></p>' : '');
    if (!is_array($stats) || empty($stats['at'])) {
        echo '<p>' . h(pt('none')) . '</p></main></body></html>';
        exit;
    }
    $songs = max(1, (int) ($stats['songs'] ?? 0));
    $cards = [
        [stat_number($stats['songs'] ?? 0), pt('songs')],
        [stat_number($stats['files'] ?? 0), pt('files')],
        [stat_number($stats['artists'] ?? 0), pt('artists')],
        [stat_number($stats['to_100_total'] ?? 0), pt('at_100')],
        [stat_number($stats['background_own'] ?? 0), pt('own_bg')],
        [stat_number($stats['dutch'] ?? 0) . ' <small>(' . round(100 * (int) ($stats['dutch'] ?? 0) / $songs) . '%)</small>', pt('dutch')],
    ];
    echo '<div class="cards">';
    foreach ($cards as [$value, $label]) {
        echo '<div class="card"><b>' . $value . '</b>' . h($label) . '</div>';
    }
    echo '</div>';
    echo '<div class="grid2"><section><h2>' . h(pt('by_kind')) . '</h2>'
        . stat_bars((array) ($stats['songs_by_kind'] ?? []), '#d9a400')
        . '<p class="note">' . h(pt('about')) . '</p></section>';
    echo '<section><h2>' . h(pt('files_kind')) . '</h2>' . stat_bars((array) ($stats['files_by_kind'] ?? []), '#5b7fbf')
        . '</section></div>';
    echo '<section><h2>' . h(pt('to_100')) . '</h2>' . stat_days((array) ($stats['to_100_days'] ?? [])) . '</section>';
    echo '<div class="grid2"><section><h2>' . h(pt('languages')) . '</h2>'
        . stat_bars((array) ($stats['languages'] ?? []), '#3f8f5a')
        . '<p class="note">' . stat_number($stats['language_unknown'] ?? 0) . ' ' . h(pt('unknown')) . '</p></section>';
    echo '<section><h2>' . h(pt('top')) . '</h2>' . stat_bars((array) ($stats['top_artists'] ?? []), '#b0553f')
        . '</section></div>';
    $tests = [];
    foreach ((array) ($stats['tests'] ?? []) as $test) {
        if (is_array($test) && (int) ($test['total'] ?? 0) > 0) {
            $tests[] = [(string) $test['code'] . ' (' . stat_number($test['done'] ?? 0) . '/'
                . stat_number($test['total']) . ')', round(100 * (int) ($test['done'] ?? 0) / (int) $test['total'])];
        }
    }
    echo '<section><h2>' . h(pt('now')) . '</h2><p>' . stat_number($stats['helpers'] ?? 0) . ' ' . h(pt('helpers'))
        . ', ' . stat_number($stats['lanes'] ?? 0) . ' ' . h(pt('lanes')) . ', '
        . stat_number($stats['busy_lanes'] ?? 0) . ' ' . h(pt('busy')) . '</p>';
    if ($tests) {
        echo '<h2>' . h(pt('tests')) . ' (%)</h2>' . stat_bars($tests, '#7a5bbf');
    }
    echo '</section><p class="note">' . h(pt('updated')) . ': ' . h(date('Y-m-d H:i', (int) $stats['at']))
        . ' &middot; KaraokeTool ' . h($stats['version'] ?? '') . '</p></main></body></html>';
    exit;
}

// -- v1.0.224: the storage's login for the server -------------------------------------------
// The owner, 4 December: his password changed - the server must mount the
// storage again with the new one. Only the main key, only POST (https).
// Written where only the server's watch (root, every 2 minutes) takes it:
// KT_SPOOL, outside the storage (which may be away without it) and
// outside the web folder; the watch puts it in /root/.kt_nas_credentials,
// removes it here and mounts again.

if (!defined('KT_SPOOL')) {
    define('KT_SPOOL', '/var/lib/kt_relay_spool');
}

function action_nas_login(array $me): never
{
    if ($me['role'] !== 'main' || ($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
        not_found();
    }
    $data = body_json();
    $user = trim((string) ($data['user'] ?? ''));
    $password = (string) ($data['password'] ?? '');
    if ($user === '' || $password === '' || preg_match('/[\r\n]/', $user . $password)) {
        fail(400, 'user and password');
    }
    if (!is_dir(KT_SPOOL) || !is_writable(KT_SPOOL)) {
        fail(503, 'no spool on the server: run kt_server_setup.sh once more');
    }
    $target = KT_SPOOL . '/nas_credentials';
    $spare = $target . '.' . getmypid() . '.tmp';
    $old = umask(0077);
    $written = file_put_contents($spare, "username={$user}\npassword={$password}\n");
    umask($old);
    if ($written === false || !rename($spare, $target)) {
        @unlink($spare);
        fail(500, 'not written');
    }
    @chmod($target, 0600);
    answer(['ok' => true]);
}

// -- the door -----------------------------------------------------------------------------

$me = who();
// v1.0.223 (the owner): without a code the page of the songs in numbers;
// v1.0.235 (the owner, 7 December: logged in once, index.php showed the
// management page): also with the key's cookie - the management is
// ?a=beheer (or ?k=...)
if (!isset($_GET['k']) && !isset($_GET['a']) && empty($_SERVER['HTTP_X_KT_KEY'])
        && ($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET') {
    public_page($me !== null && $me['role'] !== 'invite');
}
if ($me === null) {
    // a wrong code, or a question without one, stays unanswered
    not_found();
}
if (isset($_GET['k'])) {
    // the browser: the key once in the address, then in a cookie too
    // (v1.0.65: the page shows at once, also when the cookie is refused)
    setcookie('kt_key', $me['key'], ['expires' => time() + 86400 * 90,
                                     'path' => rtrim(dirname($_SERVER['SCRIPT_NAME']), '/') . '/',
                                     'secure' => !empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off',
                                     'httponly' => true, 'samesite' => 'Lax']);
}
$action = (string) ($_GET['a'] ?? '');
if ($me['role'] === 'invite' && $action !== '') {
    not_found();            // v1.0.147: the users' code installs, nothing else
}
switch ($action) {
    case '':
    case 'beheer':
        page($me);
    case 'ping':
        $version = is_file(data_path(KT_VERSION)) ? trim((string) file_get_contents(data_path(KT_VERSION))) : '';
        answer(['ok' => true, 'name' => $me['name'], 'role' => $me['role'], 'version' => $version,
                'time' => time()]);
    case 'leave':
        // v1.0.134: a helper taken off its computer revokes its own key
        if ($me['role'] !== 'helper') {
            fail(403, 'helper only');
        }
        // v1.0.145: its registration goes and a status "removed" tells
        // the program, which forgets the helper at once
        $given = json_decode((string) file_get_contents('php://input'), true);
        $host = is_array($given) ? (string) ($given['host'] ?? '') : '';
        if (!preg_match('/^[A-Za-z0-9_.-]{1,120}$/', $host) || str_contains($host, '..')) {
            $host = '';
        }
        if ($host !== '') {
            @unlink(queue_dir('helpers') . '/' . $host . '.json');
            write_json(queue_dir('workers') . '/' . $host . '-removed.json',
                       ['worker' => $host . '-removed', 'state' => 'removed',
                        'why' => 'removed', 'at' => time()]);
        }
        $known = keys();
        if (isset($known[$me['hash']])) {
            $known[$me['hash']]['revoked'] = true;
            $known[$me['hash']]['left'] = date('Y-m-d H:i');
            write_json(data_path('keys.json'), $known);
        }
        answer(['ok' => true]);
    case 'take':
        action_take($me);
    case 'beat':
        action_beat($me);
    case 'release':
        action_release($me);
    case 'finish':
        action_finish($me);
    case 'answered':
        action_answered();
    case 'claims':
        action_claims();
    case 'workers':
        answer(workers());
    case 'keys':
        // v1.0.75: the helpers' keys (their hashes) for the owner's
        // backup, and back from it - only the main key, never removing
        if ($me['role'] !== 'main') {
            not_found();
        }
        if ($_SERVER['REQUEST_METHOD'] === 'POST') {
            $given = json_decode((string) file_get_contents('php://input'), true);
            $known = keys();
            $added = 0;
            foreach (is_array($given) ? $given : [] as $hash => $entry) {
                if (is_string($hash) && preg_match('/^[0-9a-f]{64}$/', $hash)
                        && is_array($entry) && !isset($known[$hash])) {
                    $known[$hash] = $entry;
                    $added++;
                }
            }
            write_json(data_path('keys.json'), $known);
            answer(['added' => $added]);
        }
        answer(keys());
    case 'list':
        action_list();
    case 'tree':
        action_tree();
    case 'get':
        action_get();
    case 'hash':
        action_hash();
    case 'fetch_script':
        header('Content-Type: text/plain; charset=utf-8');
        echo str_replace("\n", "\r\n", fetch_script());
        exit;
    case 'put':
        action_put($me);
    case 'delete':
        action_delete($me);
    case 'mark':
        action_mark($me);
    case 'nas_login':
        action_nas_login($me);
    default:
        not_found();
}
