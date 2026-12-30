<?php
/*
 * Kate (kt), the karaoke player: the site's side.
 *
 *   kate/?z=<room>   the page for the guests' phones
 *   kate/?beheer     the customers (the main key of KaraokeTool's page)
 *   kate/?app=<code> the installer, for who got a coupling code
 *   kate/?a=...      the questions these pages and KaraokeTool ask
 *
 * The player itself is a program for Windows (../app). It belongs to a
 * customer and has a key of its own (X-Kate-Player); guests have the code of
 * the room; KaraokeTool has its main key.
 */
declare(strict_types=1);

require dirname(__DIR__) . '/config.php';
require __DIR__ . '/db.php';
require __DIR__ . '/search.php';

header('X-Robots-Tag: noindex, nofollow');
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: same-origin');
if (defined('KT_ENABLED') && !KT_ENABLED) {
    http_response_code(404);
    exit;
}

const KATE_ROOM_LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const KATE_ONLINE_S = 20;
//: How somebody wants a song that is not there yet ('': as it comes).
const KATE_WISHES = ['karaoke', 'sung'];
//: The commands a second player (or a guest, only the first two) may send.
const KATE_GUEST_COMMANDS = ['add', 'remove_own'];

function kate_answer(mixed $data): never
{
    header('Content-Type: application/json');
    header('Cache-Control: no-store');
    $text = json_encode($data, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
    if (strlen((string) $text) > 2000 && str_contains($_SERVER['HTTP_ACCEPT_ENCODING'] ?? '', 'gzip')
            && !ini_get('zlib.output_compression')) {
        header('Content-Encoding: gzip');
        $text = gzencode((string) $text, 5);
    }
    echo $text;
    exit;
}

function kate_h(mixed $text): string
{
    return htmlspecialchars((string) $text, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

function kate_body(): array
{
    $text = (string) file_get_contents('php://input');
    if (str_starts_with($text, "\x1f\x8b")) {
        $text = (string) @gzdecode($text, 64 * 1024 * 1024);
    }
    $data = json_decode($text, true);
    return is_array($data) ? $data : [];
}

function kate_text(mixed $value, int $most): string
{
    $text = is_scalar($value) ? (string) $value : '';
    $text = (string) preg_replace('/[\x00-\x1f\x7f]+/u', ' ', $text);
    return trim(mb_substr($text, 0, $most));
}

function kate_secret(int $length, string $letters = KATE_ROOM_LETTERS): string
{
    $out = '';
    for ($i = 0; $i < $length; $i++) {
        $out .= $letters[random_int(0, strlen($letters) - 1)];
    }
    return $out;
}

// -- who asks -------------------------------------------------------------------

/** KaraokeTool, or the owner's browser: the main key (its cookie is set
 *  by the page above). */
function kate_main(): bool
{
    $key = trim((string) ($_SERVER['HTTP_X_KT_KEY'] ?? ($_COOKIE['kt_key'] ?? '')));
    return $key !== '' && hash_equals(KT_MAIN_KEY_SHA256, hash('sha256', $key));
}

function kate_customer(int $id): ?array
{
    $row = kate_row('SELECT * FROM customer WHERE id=?', [$id]);
    if ($row !== null) {
        $row['look'] = json_decode((string) $row['look'], true) ?: [];
    }
    return $row;
}

function kate_player(): array
{
    kate_db();      // a server without its database says so, also to who has no player
    $key = (string) ($_SERVER['HTTP_X_KATE_PLAYER'] ?? '');
    $row = $key === '' ? null
        : kate_row('SELECT * FROM player WHERE hash=? AND revoked=0', [hash('sha256', $key)]);
    $customer = $row === null ? null : kate_customer((int) $row['customer']);
    if ($customer === null) {
        kate_fail(401, 'not coupled');
    }
    return [$row, $customer];
}

/** The player whose evening the guest is at. */
function kate_room(): array
{
    $room = strtoupper(kate_text($_GET['z'] ?? '', 12));
    $row = $room === '' ? null : kate_row('SELECT * FROM player WHERE room=? AND revoked=0', [$room]);
    $customer = $row === null ? null : kate_customer((int) $row['customer']);
    if ($customer === null) {
        if (!kate_pace('room', 30, 600)) {
            kate_fail(429, 'too often');
        }
        kate_fail(404, 'no such room');
    }
    return [$row, $customer];
}

/** A player or a guest: [player, customer, guest]. */
function kate_anyone(): array
{
    if (isset($_GET['z'])) {
        return [...kate_room(), true];
    }
    return [...kate_player(), false];
}

/** What changes something comes from our own pages only. */
function kate_only_post(): void
{
    if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST' || empty($_SERVER['HTTP_X_KATE'])) {
        kate_fail(405, 'post');
    }
}

// -- the songs --------------------------------------------------------------------

/** The song as this customer may have it: its versions that are allowed,
 *  best first. */
function kate_song(int $id, array $customer): array
{
    $song = kate_row('SELECT s.*, ' . kate_way($customer) . ' FROM song s WHERE id=?', [$id]);
    if ($song === null) {
        kate_fail(404, 'no such song');
    }
    $song['versions'] = array_values(array_filter(json_decode((string) $song['versions'], true) ?: [],
        fn($version) => match ($version['kind'] ?? '') {
            'bought' => (bool) $customer['bought'],
            'video' => (bool) $customer['loose'],
            default => true,
        }));
    if (!$song['versions']) {
        kate_fail(403, 'not for this customer');
    }
    return $song;
}

/** The lyrics with times somebody made better: approved by the owner, or
 *  this customer's own. */
function kate_fixed(string $key, int $customer): ?array
{
    return kate_row("SELECT id, timing, LENGTH(timing) AS size FROM fix WHERE song_key=?
        AND (state='ok' OR (state='new' AND customer=?))
        ORDER BY (state='new') DESC, id DESC LIMIT 1", [$key, $customer]);
}

/** Where a file of the song is on the storage. */
function kate_file(string $name): string
{
    if ($name === '' || str_contains($name, '..') || str_contains($name, "\0")) {
        kate_fail(404, 'no such file');
    }
    return KT_KATE_MEDIA . '/' . ltrim(str_replace('\\', '/', $name), '/');
}

/** The versions with the size and the time of their files as they are now;
 *  a version of which a file is gone is left out. */
function kate_song_answer(int $id, array $customer): never
{
    $song = kate_song($id, $customer);
    $fixed = kate_fixed($song['song_key'], (int) $customer['id']);
    if (!is_dir(KT_KATE_MEDIA)) {
        kate_fail(503, 'storage away');
    }
    $versions = [];
    foreach ($song['versions'] as $number => $version) {
        $parts = [];
        foreach ($version['parts'] as $part => $name) {
            if ($part === 'timing' && $fixed !== null) {
                $parts[$part] = ['size' => (int) $fixed['size'], 'stamp' => 'fix' . $fixed['id']];
                continue;
            }
            $file = kate_file((string) $name);
            if (!is_file($file) || !filesize($file)) {
                continue 2;
            }
            $parts[$part] = ['size' => filesize($file), 'stamp' => (string) filemtime($file)];
        }
        $versions[] = ['v' => $number, 'kind' => $version['kind'], 'voice' => (int) ($version['voice'] ?? 0), 'parts' => $parts];
    }
    if (!$versions) {
        kate_fail(410, 'files gone');
    }
    kate_answer(kate_brief($song) + ['versions' => $versions]);
}

/** A piece of a file of a song (the player asks 4 MB at a time and goes on
 *  where it was). */
function kate_media(array $customer): never
{
    $song = kate_song((int) ($_GET['id'] ?? 0), $customer);
    $part = (string) ($_GET['part'] ?? '');
    $version = $song['versions'][(int) ($_GET['v'] ?? 0)] ?? null;
    if ($version === null || !isset($version['parts'][$part])) {
        kate_fail(404, 'no such part');
    }
    header('Content-Type: application/octet-stream');
    header('Cache-Control: no-store');
    if ($part === 'timing' && ($fixed = kate_fixed($song['song_key'], (int) $customer['id'])) !== null) {
        header('X-Kate-Size: ' . strlen($fixed['timing']));
        echo substr($fixed['timing'], max(0, (int) ($_GET['offset'] ?? 0)));
        exit;
    }
    $file = kate_file((string) $version['parts'][$part]);
    if (!is_file($file)) {
        kate_fail(is_dir(KT_KATE_MEDIA) ? 410 : 503, is_dir(KT_KATE_MEDIA) ? 'file gone' : 'storage away');
    }
    kate_send_file($file, max(0, (int) ($_GET['offset'] ?? 0)), min(max(0, (int) ($_GET['length'] ?? 4194304)), 8388608));
}

/** A file, or a piece of it. */
function kate_send_file(string $file, int $offset, int $length): never
{
    $size = (int) filesize($file);
    $left = max(0, min($length, $size - $offset));
    header('Content-Type: application/octet-stream');
    header('Cache-Control: no-store');
    header('X-Kate-Size: ' . $size);
    header('Content-Length: ' . $left);
    $handle = fopen($file, 'rb');
    if ($handle === false) {
        kate_fail(503, 'cannot read');
    }
    fseek($handle, $offset);
    while ($left > 0 && !feof($handle)) {
        $piece = fread($handle, min(262144, $left));
        if ($piece === false || $piece === '') {
            break;
        }
        echo $piece;
        flush();
        $left -= strlen($piece);
    }
    fclose($handle);
    exit;
}

/** Every song for the player's own search, as short rows. */
function kate_every_song(array $customer): never
{
    $rev = kate_rev($customer);
    if (($_GET['rev'] ?? '') === $rev) {
        kate_answer(['rev' => $rev]);
    }
    header('Content-Type: application/json');
    header('Cache-Control: no-store');
    $zip = str_contains($_SERVER['HTTP_ACCEPT_ENCODING'] ?? '', 'gzip') ? deflate_init(ZLIB_ENCODING_GZIP, ['level' => 5]) : null;
    if ($zip) {
        header('Content-Encoding: gzip');
    }
    $say = function (string $text, bool $last = false) use ($zip): void {
        echo $zip ? deflate_add($zip, $text, $last ? ZLIB_FINISH : ZLIB_NO_FLUSH) : $text;
    };
    $say('{"rev":' . json_encode($rev) . ',"songs":[');
    // row by row, not all of them in memory first
    $found = kate_db()->query('SELECT s.id, s.artist, s.title, s.lang, s.pop, s.also, ' . kate_way($customer) . ', s.cats FROM song s WHERE '
        . kate_allowed($customer), MYSQLI_USE_RESULT);
    $some = '';
    $first = true;
    while (($row = $found->fetch_row()) !== null) {
        $some .= ($first ? '' : ',') . json_encode($row, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
        $first = false;
        if (strlen($some) > 65536) {
            $say($some);
            $some = '';
        }
    }
    $say($some . ']}', true);
    exit;
}

// -- counts (which song, never who) --------------------------------------------------

function kate_count(int $customer, int $song, int $asked, int $sung, string $day = ''): void
{
    $row = kate_row('SELECT song_key FROM song WHERE id=?', [$song]);
    if ($row === null) {
        return;
    }
    if (!preg_match('/^20\d\d-\d\d-\d\d$/', $day)) {
        $day = date('Y-m-d');
    }
    kate_run('INSERT INTO asked (customer, song_key, day, asked, sung, changed) VALUES (?, ?, ?, ?, ?, ?) ON DUPLICATE KEY UPDATE
        asked=asked+VALUES(asked), sung=sung+VALUES(sung), changed=VALUES(changed)',
        [$customer, $row['song_key'], $day, $asked, $sung, time()]);
    kate_run('UPDATE song SET pop=pop+? WHERE id=?', [KATE_ASKED * ($asked + 2 * $sung), $song]);
}

function kate_missed(string $typed): void
{
    $text = substr(kate_plain($typed), 0, 60);
    if (strlen($text) >= 4) {
        kate_run('INSERT INTO missed VALUES (?, ?, 1, ?) ON DUPLICATE KEY UPDATE
            times=times+1, changed=VALUES(changed)', [$text, date('Y-m-d'), time()]);
    }
}

function kate_ask(array $customer, array $data): array
{
    $artist = kate_text($data['artist'] ?? '', 100);
    $title = kate_text($data['title'] ?? '', 120);
    $wish = in_array($data['wish'] ?? '', KATE_WISHES, true) ? $data['wish'] : '';
    $link = kate_text($data['link'] ?? '', 200);
    if (!preg_match('#^https://(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/[\w?=&./%-]+$#', $link)) {
        $link = '';
    }
    $lyrics = trim(mb_substr(is_string($data['lyrics'] ?? null) ? $data['lyrics'] : '', 0, 8000));
    if ($title === '' || ($artist === '' && $link === '')) {
        kate_fail(400, 'artist and title');
    }
    $same = null;
    foreach (kate_rows("SELECT * FROM request WHERE customer=? AND state NOT IN ('done', 'refused')", [(int) $customer['id']]) as $row) {
        if (kate_plain($row['artist'] . $row['title']) === kate_plain($artist . $title)) {
            $same = $row;
        }
    }
    if ($same !== null) {
        kate_run('UPDATE request SET votes=votes+1, lyrics=CASE WHEN lyrics=\'\' THEN ? ELSE lyrics END,
            link=CASE WHEN link=\'\' THEN ? ELSE link END, wish=CASE WHEN wish=\'\' THEN ? ELSE wish END, changed=? WHERE id=?', [$lyrics, $link, $wish, time(), (int) $same['id']]);
        return ['id' => (int) $same['id'], 'votes' => (int) $same['votes'] + 1];
    }
    $open = (int) kate_row("SELECT COUNT(*) AS n FROM request WHERE customer=? AND at > ?", [(int) $customer['id'], time() - 86400])['n'];
    if ($open >= 100) {
        kate_fail(429, 'too many requests today');
    }
    kate_run('INSERT INTO request (customer, artist, title, link, lyrics, wish, at, changed) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        [(int) $customer['id'], $artist, $title, $link, $lyrics, $wish, time(), time()]);
    return ['id' => kate_new_id(), 'votes' => 1];
}

/** A better text with its times: {lines: [{words: [{text, start, end}]}]}. */
function kate_give_fix(array $customer, array $data, bool $guest): never
{
    $song = kate_song((int) ($data['song'] ?? 0), $customer);
    $timing = $data['timing'] ?? null;
    if (!is_array($timing) || !is_array($timing['lines'] ?? null) || !$timing['lines'] || count($timing['lines']) > 600) {
        kate_fail(400, 'no lines');
    }
    foreach ($timing['lines'] as $line) {
        foreach (is_array($line['words'] ?? null) ? $line['words'] : kate_fail(400, 'no words') as $word) {
            if (!is_string($word['text'] ?? null) || !is_numeric($word['start'] ?? null) || !is_numeric($word['end'] ?? null)) {
                kate_fail(400, 'a word without a time');
            }
        }
    }
    $text = (string) json_encode($timing, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
    if (strlen($text) > 600000) {
        kate_fail(400, 'too long');
    }
    // what a guest thinks better shows on no screen before the owner said yes
    $state = $guest ? 'guest' : 'new';
    kate_run('DELETE FROM fix WHERE song_key=? AND customer=? AND state=?', [$song['song_key'], (int) $customer['id'], $state]);
    kate_run('INSERT INTO fix (song_key, customer, timing, state, at, changed, note) VALUES (?, ?, ?, ?, ?, ?, ?)',
        [$song['song_key'], (int) $customer['id'], $text, $state, time(), time(), kate_text($data['note'] ?? '', 200)]);
    kate_answer(['ok' => true]);
}

// -- the players --------------------------------------------------------------------

function kate_pair(): never
{
    kate_only_post();
    if (!kate_pace('pair', 10, 600)) {
        kate_fail(429, 'too often');
    }
    $data = kate_body();
    $code = strtoupper((string) preg_replace('/[^A-Za-z0-9]/', '', (string) ($data['code'] ?? '')));
    $row = kate_row('SELECT * FROM code WHERE hash=? AND expires > ?', [hash('sha256', $code), time()]);
    if ($row === null) {
        kate_fail(403, 'wrong code');
    }
    kate_run('DELETE FROM code WHERE hash=?', [$row['hash']]);
    $key = bin2hex(random_bytes(24));
    kate_run('INSERT INTO player (customer, name, hash, room, made, state) VALUES (?, ?, ?, ?, ?, \'\')',
        [(int) $row['customer'], kate_text($data['name'] ?? '', 40) ?: 'Kate', hash('sha256', $key), kate_secret(6), time()]);
    kate_answer(['ok' => true, 'key' => $key]);
}

/** The newest installer on the storage, as build.js wrote it down:
 *  {version, file, size, sha256}; none: null. */
function kate_app(): ?array
{
    $note = json_decode((string) @file_get_contents(KT_KATE_APP . '/kate.json'), true);
    if (!is_array($note) || !preg_match('/^[\w.-]+\.exe$/', (string) ($note['file'] ?? ''))
            || !is_file(KT_KATE_APP . '/' . $note['file'])) {
        return null;
    }
    return ['version' => (string) $note['version'], 'file' => $note['file'], 'size' => (int) $note['size'], 'sha256' => (string) $note['sha256']];
}

/** Whole for who still has to install (?app=<coupling code>), in pieces for
 *  a player that renews itself. */
function kate_app_send(bool $whole): never
{
    $app = kate_app() ?? kate_fail(404, 'no installer');
    if ($whole) {
        header('Content-Disposition: attachment; filename="' . $app['file'] . '"');
    }
    kate_send_file(KT_KATE_APP . '/' . $app['file'], max(0, (int) ($_GET['offset'] ?? 0)),
        $whole ? PHP_INT_MAX : min(8388608, max(1, (int) ($_GET['length'] ?? 4194304))));
}

/** The page for a new customer: the installer, and the line to couple with.
 *  It is there as long as his coupling code is. */
function kate_app_page(string $code): never
{
    $code = strtoupper((string) preg_replace('/[^A-Za-z0-9]/', '', $code));
    if (!kate_pace('app', 60, 600)) {
        kate_fail(429, 'too often');
    }
    if (kate_row('SELECT hash FROM code WHERE hash=? AND expires > ?', [hash('sha256', $code), time()]) === null) {
        kate_fail(404, 'no such code');
    }
    if (isset($_GET['get'])) {
        kate_app_send(true);
    }
    $app = kate_app();
    $dutch = !str_starts_with(strtolower($_SERVER['HTTP_ACCEPT_LANGUAGE'] ?? 'nl'), 'en');
    header('Content-Type: text/html; charset=utf-8');
    header('Cache-Control: no-store');
    header('Referrer-Policy: no-referrer');
    header("Content-Security-Policy: default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'");
    echo '<!DOCTYPE html><html lang="' . ($dutch ? 'nl' : 'en') . '"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        . '<title>Kate</title><link rel="icon" href="icon-192.png"><link rel="stylesheet" href="kate.css"></head><body><div class="card"><img src="icon-192.png" alt="" width="72" height="72"><h1>Kate</h1>';
    if ($app === null) {
        echo '<p>' . ($dutch ? 'Er staat nog geen installatiebestand klaar.' : 'There is no installer yet.') . '</p>';
    } else {
        echo '<p><a href="?app=' . $code . '&amp;get=1">' . ($dutch ? 'Kate voor Windows ophalen' : 'Get Kate for Windows') . '</a> <span class="small">('
            . kate_h($app['version']) . ', ' . round($app['size'] / 1e6) . ' MB)</span></p><p class="small">'
            . ($dutch ? 'Beheerdersrechten zijn niet nodig. Windows kan melden dat de maker onbekend is: kies dan Meer informatie en Toch uitvoeren. Weghalen kan bij Instellingen, Apps.'
                : 'No administrator is needed. Windows may say the maker is unknown: choose More info and Run anyway. It is removed in Settings, Apps.') . '</p>';
    }
    echo '<p>' . ($dutch ? 'Plak in Kate deze koppelregel (een keer te gebruiken):' : 'Paste this coupling line in Kate (to use once):') . '</p><p><b>'
        . kate_h(kate_line($code)) . '</b></p></div></body></html>';
    exit;
}

/** What somebody pastes in Kate: where the site is, and his code. */
function kate_line(string $code): string
{
    $safe = !empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off';
    return ($safe ? 'https' : 'http') . '://' . ($_SERVER['HTTP_HOST'] ?? '') . rtrim(dirname($_SERVER['SCRIPT_NAME']), '/')
        . '/#' . substr($code, 0, 4) . '-' . substr($code, 4);
}

function kate_me(array $player, array $customer): array
{
    return ['player' => ['id' => (int) $player['id'], 'name' => $player['name'], 'room' => $player['room']],
            'customer' => ['id' => (int) $customer['id'], 'name' => $customer['name'], 'look' => (object) $customer['look'],
                           'stamp' => (int) $customer['stamp'], 'bought' => (bool) $customer['bought'],
                           'loose' => (bool) $customer['loose']],
            'songs_rev' => kate_rev($customer)];
}

/** The player tells how it stands and hears what others want of it. */
function kate_tell(array $player, array $customer): never
{
    kate_only_post();
    $data = kate_body();
    $id = (int) $player['id'];
    $now = time();
    if (isset($data['state']) && is_array($data['state'])) {
        $text = (string) json_encode($data['state'], JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
        if (strlen($text) < 400000) {
            kate_run('UPDATE player SET state=?, state_rev=state_rev+1, seen=?, plays=1 WHERE id=?', [$text, $now, $id]);
        }
    } elseif ($now - (int) $player['seen'] >= 5 || !$player['plays']) {
        kate_run('UPDATE player SET seen=?, plays=1 WHERE id=?', [$now, $id]);
    }
    kate_run('DELETE FROM command WHERE player=? AND id <= ?', [$id, (int) ($data['heard'] ?? 0)]);
    $out = kate_rows('SELECT id, data FROM command WHERE player=? AND at > ? ORDER BY id LIMIT 200', [$id, $now - 600]);
    kate_tidy();
    kate_answer(['commands' => array_map(fn($row) => ['id' => (int) $row['id']] + (json_decode($row['data'], true) ?: []), $out),
        'watched' => $now - (int) $player['watched'] < 15, 'has_state' => $player['state'] !== '' || isset($data['state']),
        'stamp' => (int) $customer['stamp'], 'songs_rev' => kate_rev($customer),
        'requests' => (int) kate_row("SELECT COUNT(*) AS n FROM request WHERE customer=? AND state='new'", [(int) $customer['id']])['n']]);
}

function kate_send(int $player, array $command): void
{
    $waiting = (int) kate_row('SELECT COUNT(*) AS n FROM command WHERE player=?', [$player])['n'];
    if ($waiting > 500) {
        kate_fail(429, 'too many commands');
    }
    unset($command['id']);
    kate_run('INSERT INTO command (player, data, at) VALUES (?, ?, ?)',
        [$player, json_encode($command, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE), time()]);
}

/** Another player of the same customer. */
function kate_other(array $customer): array
{
    $row = kate_row('SELECT * FROM player WHERE id=? AND customer=? AND revoked=0',
        [(int) ($_GET['player'] ?? 0), (int) $customer['id']]);
    return $row ?? kate_fail(404, 'no such player');
}

// -- the guests -----------------------------------------------------------------------

function kate_guest_state(array $player, array $customer): never
{
    $state = json_decode((string) $player['state'], true) ?: [];
    $who = kate_text($_GET['who'] ?? '', 40);
    $line = fn($entry) => ['qid' => $entry['qid'] ?? '', 'artist' => $entry['artist'] ?? '', 'title' => $entry['title'] ?? '',
        'singer' => $entry['singer'] ?? '', 'wait' => $entry['wait'] ?? null,
        'approve' => !empty($entry['approve']), 'voice' => (int) ($entry['voice'] ?? 0), 'mine' => $who !== '' && ($entry['who'] ?? '') === $who];
    kate_answer(['customer' => $customer['name'], 'open' => ($state['options']['guests'] ?? true) !== false,
        'online' => time() - (int) $player['seen'] < 60, 'most' => (int) ($state['options']['most'] ?? 0),
        'now' => empty($state['now']) ? null : $line($state['now']), 'playing' => !empty($state['playing']),
        'queue' => array_map($line, array_slice((array) ($state['queue'] ?? []), 0, 100))]);
}

function kate_guest_command(array $player, array $customer): never
{
    kate_only_post();
    if (!kate_pace('guest', 20, 300)) {
        kate_fail(429, 'too often');
    }
    $data = kate_body();
    $do = (string) ($data['do'] ?? '');
    if (!in_array($do, KATE_GUEST_COMMANDS, true)) {
        kate_fail(403, 'not for guests');
    }
    $state = json_decode((string) $player['state'], true) ?: [];
    if ($do === 'add') {
        if (($state['options']['guests'] ?? true) === false) {
            kate_fail(403, 'closed');
        }
        $song = kate_song((int) ($data['song'] ?? 0), $customer);
        $singer = kate_text($data['singer'] ?? '', 40);
        $who = kate_text($data['who'] ?? '', 40);
        if ($singer === '' || strlen($who) < 8) {
            kate_fail(400, 'a name');
        }
        kate_send((int) $player['id'], ['do' => 'add', 'song' => kate_brief($song), 'singer' => $singer, 'who' => $who, 'guest' => true,
            'voice' => min(2, max(0, (int) ($data['voice'] ?? 0)))]);
        $typed = substr(kate_plain((string) ($data['typed'] ?? '')), 0, 60);
        if (strlen($typed) >= 4) {
            kate_run('INSERT INTO typed VALUES (?, ?, 1) ON DUPLICATE KEY UPDATE times=times+1', [$typed, (int) $song['id']]);
        }
    } else {
        kate_send((int) $player['id'], ['do' => 'remove_own', 'qid' => kate_text($data['qid'] ?? '', 40),
                                        'who' => kate_text($data['who'] ?? '', 40)]);
    }
    kate_answer(['ok' => true]);
}

// -- KaraokeTool: its register and what comes back ---------------------------------------

function kate_sync_put(): never
{
    $data = kate_body();
    if (($data['epoch'] ?? '') !== kate_meta('epoch')) {
        kate_fail(409, 'another database');
    }
    $db = kate_db();
    $db->begin_transaction();
    foreach ((array) ($data['songs'] ?? []) as $row) {
        $versions = array_filter((array) ($row['v'] ?? []), 'is_array');
        $kinds = array_column($versions, 'kind');
        $values = [mb_substr((string) $row['a'], 0, 500), mb_substr((string) $row['t'], 0, 500), (string) ($row['l'] ?? ''), (string) ($row['x'] ?? ''),
            (string) json_encode($row['v'] ?? [], JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE),
            (int) (bool) array_diff($kinds, ['bought', 'video']), (int) in_array('bought', $kinds, true),
            (int) in_array('video', $kinds, true),
            (int) (bool) array_filter($versions, fn($one) => !empty($one['voice'])),
            in_array('soft', $kinds, true) ? 2 : (int) (bool) array_filter($versions, fn($one) => empty($one['voice']) && !in_array($one['kind'] ?? '', ['bought', 'video'], true)),
            substr(kate_plain((string) $row['a']), 0, 190), substr(kate_plain((string) $row['t']), 0, 190), (int) ($row['c'] ?? 0) & 65535];
        $old = kate_row('SELECT id, artist, title, also FROM song WHERE song_key=?', [(string) $row['k']]);
        if ($old === null) {
            kate_run('INSERT INTO song (artist, title, lang, also, versions, own, bought, loose, sung, clear, nart, ntit, cats, song_key)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', [...$values, (string) $row['k']]);
            $id = kate_new_id();
        } else {
            $id = (int) $old['id'];
            kate_run('UPDATE song SET artist=?, title=?, lang=?, also=?, versions=?, own=?, bought=?, loose=?, sung=?, clear=?,
                nart=?, ntit=?, cats=? WHERE id=?', [...$values, $id]);
        }
        $pop = kate_row('SELECT SUM(asked + 2 * sung) AS n FROM asked WHERE song_key=?', [(string) $row['k']]);
        kate_run('UPDATE song SET pop=? WHERE id=?', [(int) ($row['n'] ?? 0) + KATE_ASKED * (int) $pop['n'], $id]);
        if ($old === null || [$old['artist'], $old['title'], $old['also']] !== [$values[0], $values[1], $values[3]]) {
            kate_index_song($id, $values[0], $values[1], $values[3]);
        }
    }
    foreach ((array) ($data['gone'] ?? []) as $key) {
        $old = kate_row('SELECT id FROM song WHERE song_key=?', [(string) $key]);
        if ($old !== null) {
            kate_run('DELETE FROM song_word WHERE song=?', [(int) $old['id']]);
            kate_run('DELETE FROM song WHERE id=?', [(int) $old['id']]);
        }
    }
    if (!empty($data['last'])) {
        kate_songs_changed();
    }
    $db->commit();
    kate_answer(['ok' => true, 'songs' => kate_song_count()]);
}

/** What the pages gathered since $since: per customer and day how often a
 *  song was asked and sung (no names), what was looked for in vain, the
 *  requests to make and the approved lyrics. */
function kate_sync_get(): never
{
    $since = (int) ($_GET['since'] ?? 0);
    $names = array_column(kate_rows('SELECT id, name FROM customer'), 'name', 'id');
    $named = fn($rows) => array_map(fn($row) => ['customer' => $names[$row['customer']] ?? '?'] + $row, $rows);
    kate_answer(['at' => time(), 'epoch' => kate_meta('epoch'),
        'asked' => $named(kate_rows('SELECT customer, song_key, day, asked, sung FROM asked WHERE changed >= ?', [$since])),
        'missed' => kate_rows('SELECT text, day, times FROM missed WHERE changed >= ?', [$since]),
        'requests' => $named(kate_rows("SELECT id, customer, artist, title, link, lyrics, state, votes, wish, at FROM request
            WHERE state IN ('approved', 'making')")),
        'fixes' => $named(kate_rows("SELECT id, customer, song_key, timing, changed FROM fix WHERE state='ok' AND changed >= ?", [$since]))]);
}

/** What is on the site now, as KaraokeTool counts it too (site_sum). */
function kate_site_sum(): string
{
    $lines = ['index.php:' . hash_file('sha256', dirname(__DIR__) . '/index.php')];
    foreach (scandir(__DIR__) ?: [] as $name) {
        if (is_file(__DIR__ . '/' . $name)) {
            $lines[] = 'kate/' . $name . ':' . hash_file('sha256', __DIR__ . '/' . $name);
        }
    }
    sort($lines, SORT_STRING);
    return substr(hash('sha256', implode("\n", $lines)), 0, 16);
}

/** A word from the job of root that puts a new version in. */
function kate_note(string $name): string
{
    return trim((string) @file_get_contents(KT_KATE_DIR . '/' . $name, false, null, 0, 200));
}

/** A new version of this site, signed: laid ready for that job, which is
 *  the one that looks whether it is ours. */
function kate_sync_site(): never
{
    $data = kate_body();
    $package = base64_decode((string) ($data['package'] ?? ''), true);
    $sign = base64_decode((string) ($data['sign'] ?? ''), true);
    if (!$package || !$sign || strlen($sign) > 4096) {
        kate_fail(400, 'no package');
    }
    @unlink(KT_KATE_DIR . '/site_said');
    $there = file_put_contents(KT_KATE_DIR . '/site.sig', $sign) !== false
        && file_put_contents(KT_KATE_DIR . '/site.part', $package) === strlen($package)
        && rename(KT_KATE_DIR . '/site.part', KT_KATE_DIR . '/site.tgz');
    $there ? kate_answer(['ok' => true]) : kate_fail(507, 'no room');
}

/** How long this server takes to search, in ms: it is a slow one. */
function kate_sync_pace(): never
{
    $all = ['id' => 0, 'bought' => 1, 'loose' => 1];
    $out = [];
    foreach (['love me', 'ik hou van jou', 'vleiger', 'abba dancing', 'bietels'] as $typed) {
        $began = microtime(true);
        kate_search($typed, '', $all);
        $out[$typed] = (int) round((microtime(true) - $began) * 1000);
    }
    kate_answer(['search' => $out, 'load' => (sys_getloadavg() ?: [0])[0]]);
}

function kate_sync_requests(): never
{
    foreach ((array) (kate_body()['requests'] ?? []) as $row) {
        $state = (string) ($row['state'] ?? '');
        if (in_array($state, ['making', 'done', 'refused'], true)) {
            $song = kate_row('SELECT id FROM song WHERE song_key=?', [(string) ($row['song_key'] ?? '')]);
            kate_run('UPDATE request SET state=?, song=?, changed=? WHERE id=?', [$state, $song['id'] ?? null, time(), (int) $row['id']]);
        }
    }
    kate_answer(['ok' => true]);
}

// -- the door ------------------------------------------------------------------------------

function kate_api(string $action): never
{
    if (str_starts_with($action, 'sync_')) {
        if (!kate_main()) {
            kate_fail(404, 'no');
        }
        match ($action) {
            'sync_site' => kate_sync_site(),
            'sync_pace' => kate_sync_pace(),
            'sync_state' => kate_answer(['site' => kate_site_sum(), 'updater' => kate_note('updater'), 'said' => kate_note('site_said'),
                'waits' => is_file(KT_KATE_DIR . '/site.tgz'), 'epoch' => kate_meta('epoch'), 'songs' => kate_song_count(),
                'schema' => KATE_SCHEMA, 'media' => is_dir(KT_KATE_MEDIA)]),
            'sync_put' => kate_sync_put(),
            'sync_get' => kate_sync_get(),
            'sync_requests' => kate_sync_requests(),
            default => kate_fail(404, 'no'),
        };
    }
    if ($action === 'pair') {
        kate_pair();
    }
    if (in_array($action, ['search', 'text', 'fix', 'request', 'background', 'requests'], true)) {
        [$player, $customer, $guest] = kate_anyone();
        if ($guest && !kate_pace($action, $action === 'search' ? 600 : 30, 300)) {
            kate_fail(429, 'too often');
        }
        switch ($action) {
            case 'search':
                $typed = (string) ($_GET['q'] ?? '');
                $found = kate_search($typed, substr(kate_plain((string) ($_GET['lang'] ?? '')), 0, 3), $customer, 40, max(0, min(65535, (int) ($_GET['cat'] ?? 0))));
                if (!empty($_GET['done']) && !$found['hits']) {
                    kate_missed($typed);
                }
                kate_answer($found);
            case 'text':
                $song = kate_song((int) ($_GET['id'] ?? 0), $customer);
                foreach ($song['versions'] as $number => $version) {
                    if (isset($version['parts']['timing'])) {
                        $_GET = ['id' => $song['id'], 'v' => $number, 'part' => 'timing', 'length' => 4000000] + $_GET;
                        kate_media($customer);
                    }
                }
                kate_fail(404, 'no lyrics of our own');
            case 'fix':
                kate_only_post();
                kate_give_fix($customer, kate_body(), $guest);
            case 'request':
                kate_only_post();
                kate_answer(kate_ask($customer, kate_body()));
            case 'requests':
                kate_answer(['requests' => array_map(fn($row) => $guest ? array_diff_key($row, ['lyrics' => 1, 'link' => 1]) : $row,
                    kate_rows("SELECT id, artist, title, link, lyrics, state, votes, wish, at, song FROM request WHERE customer=?
                        AND (state NOT IN ('refused') AND at > ?) ORDER BY id DESC LIMIT 100",
                        [(int) $customer['id'], time() - 86400 * ($guest ? 7 : 60)]))]);
            case 'background':
                $file = KT_KATE_DIR . '/background_' . (int) $customer['id'];
                if (!is_file($file)) {
                    kate_fail(404, 'none');
                }
                header('Content-Type: ' . ($customer['look']['background'] ?? 'image/jpeg'));
                header('Cache-Control: private, max-age=31536000');
                header('Content-Length: ' . filesize($file));
                readfile($file);
                exit;
        }
    }
    if ($action === 'room') {
        kate_guest_state(...kate_room());
    }
    if ($action === 'guest') {
        kate_guest_command(...kate_room());
    }
    [$player, $customer] = kate_player();
    switch ($action) {
        case 'me':
            kate_answer(kate_me($player, $customer));
        case 'app':
            kate_answer(kate_app() ?? ['version' => '0']);
        case 'app_get':
            kate_app_send(false);
        case 'songs':
            kate_every_song($customer);
        case 'song':
            kate_song_answer((int) ($_GET['id'] ?? 0), $customer);
        case 'media':
            kate_media($customer);
        case 'popular':
            kate_answer(['songs' => kate_popular($customer, '', min(1000, max(1, (int) ($_GET['most'] ?? 100))))]);
        case 'tell':
            kate_tell($player, $customer);
        case 'count':
            kate_only_post();
            $data = kate_body();
            foreach (array_slice((array) ($data['songs'] ?? []), 0, 500) as $row) {
                kate_count((int) $customer['id'], (int) ($row['song'] ?? 0), min(50, max(0, (int) ($row['asked'] ?? 0))),
                    min(50, max(0, (int) ($row['sung'] ?? 0))), (string) ($row['day'] ?? ''));
            }
            foreach (array_slice((array) ($data['missed'] ?? []), 0, 100) as $typed) {
                kate_missed((string) $typed);
            }
            kate_answer(['ok' => true]);
        case 'players':
            kate_answer(['players' => array_map(fn($row) => ['id' => (int) $row['id'], 'name' => $row['name'],
                'online' => time() - (int) $row['seen'] < KATE_ONLINE_S], kate_rows('SELECT * FROM player WHERE customer=?
                AND revoked=0 AND plays=1 AND id != ? ORDER BY seen DESC LIMIT 20', [(int) $customer['id'], (int) $player['id']]))]);
        case 'watch':
            $other = kate_other($customer);
            if (time() - (int) $other['watched'] >= 5) {
                kate_run('UPDATE player SET watched=? WHERE id=?', [time(), (int) $other['id']]);
            }
            $same = (string) ($_GET['rev'] ?? '') === (string) $other['state_rev'];
            kate_answer(['rev' => (int) $other['state_rev'], 'online' => time() - (int) $other['seen'] < KATE_ONLINE_S,
                'state' => $same ? null : json_decode((string) $other['state'], true), 'room' => $other['room'], 'name' => $other['name']]);
        case 'send':
            kate_only_post();
            kate_send((int) kate_other($customer)['id'], kate_body());
            kate_answer(['ok' => true]);
        case 'request_set':
            kate_only_post();
            $data = kate_body();
            $state = ($data['state'] ?? '') === 'approved' ? 'approved' : 'refused';
            kate_run("UPDATE request SET state=?, changed=?, lyrics=COALESCE(?, lyrics) WHERE id=? AND customer=? AND state IN ('new', 'approved')",
                [$state, time(), isset($data['lyrics']) ? mb_substr((string) $data['lyrics'], 0, 8000) : null,
                 (int) ($data['id'] ?? 0), (int) $customer['id']]);
            kate_answer(['ok' => true]);
        case 'layout':
            // how the windows stand, kept with the customer (none: taken away)
            kate_only_post();
            $layout = kate_body()['layout'] ?? null;
            $look = $customer['look'];
            unset($look['layout']);
            if (is_array($layout)) {
                $look['layout'] = ['order' => array_slice(array_map(fn($name) => kate_text($name, 12), (array) ($layout['order'] ?? [])), 0, 8)];
                foreach (['middle', 'left', 'right'] as $line) {
                    $look['layout'][$line] = min(0.9, max(0.1, (float) ($layout[$line] ?? 0.5)));
                }
            }
            kate_run('UPDATE customer SET look=?, stamp=stamp+1 WHERE id=?', [json_encode($look), (int) $customer['id']]);
            kate_answer(['ok' => true]);
        case 'new_room':
            // a new evening: the guests of before cannot get in any more
            kate_only_post();
            $room = kate_secret(6);
            kate_run('UPDATE player SET room=? WHERE id=?', [$room, (int) $player['id']]);
            kate_answer(['room' => $room]);
        case 'leave':
            kate_only_post();
            kate_run('UPDATE player SET revoked=1, room=NULL, state=\'\' WHERE id=?', [(int) $player['id']]);
            kate_answer(['ok' => true]);
        default:
            kate_fail(404, 'no');
    }
}

function kate_shell(string $script): never
{
    header('Content-Type: text/html; charset=utf-8');
    header('Cache-Control: no-cache');
    header("Content-Security-Policy: default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'");
    echo '<!DOCTYPE html><html lang="nl"><head><meta charset="utf-8">'
        . '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
        . '<meta name="robots" content="noindex, nofollow"><meta name="theme-color" content="#14131a"><title>Kate</title>'
        . '<link rel="icon" href="icon-192.png"><link rel="apple-touch-icon" href="icon-192.png">'
        . '<link rel="stylesheet" href="kate.css"></head><body><div id="kate"></div>'
        . '<script type="module" src="' . $script . '"></script></body></html>';
    exit;
}

try {
    if (isset($_GET['a'])) {
        kate_api((string) $_GET['a']);
    }
    if (isset($_GET['beheer'])) {
        require __DIR__ . '/manage.php';
        kate_manage();
    }
    if (isset($_GET['z'])) {
        kate_shell('guest.js');
    }
    if (isset($_GET['app'])) {
        kate_app_page((string) $_GET['app']);
    }
    http_response_code(404);
} catch (Exception $wrong) {
    error_log('Kate: ' . $wrong->getMessage());
    kate_fail(500, 'something went wrong on the server');
}
