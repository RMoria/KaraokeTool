<?php
/*
 * Kate: the database on the web server (MariaDB, the one SME Server has).
 * The songs come from KaraokeTool's register (parts/kate/__init__.py sends
 * what changed); customers, players, requests and counts are made here.
 *
 * kt_server_setup.sh makes the database with a user of its own; how to get
 * in is in KT_KATE_DIR/login.php, which only root and the web server read.
 */
declare(strict_types=1);

if (!defined('KT_KATE_DIR')) {
    define('KT_KATE_DIR', '/var/lib/kt_kate');
}
// the songs themselves: on the network storage the server has mounted
if (!defined('KT_KATE_MEDIA')) {
    define('KT_KATE_MEDIA', dirname(KT_DATA) . '/kt_media');
}
// the installer of the player: beside the files KaraokeTool puts ready
if (!defined('KT_KATE_APP')) {
    define('KT_KATE_APP', dirname(KT_DATA) . '/kate_server');
}
const KATE_SCHEMA = 4;
// a song's place among the known ones: how many made it, and five for every
// time it was asked, ten for every time it was sung
const KATE_ASKED = 5;

function kate_db(): mysqli
{
    static $db = null;
    if ($db !== null) {
        return $db;
    }
    if (!function_exists('mysqli_stmt_get_result')) {
        kate_fail(503, 'php without mysqli: run kt_server_setup.sh');
    }
    $login = @include KT_KATE_DIR . '/login.php';
    if (!is_array($login)) {
        kate_fail(503, 'no database: run kt_server_setup.sh');
    }
    mysqli_report(MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT);
    try {
        $made = mysqli_init();
        $made->options(MYSQLI_OPT_CONNECT_TIMEOUT, 5);
        // numbers as numbers, also of a question that is not prepared
        $made->options(MYSQLI_OPT_INT_AND_FLOAT_NATIVE, 1);
        $made->real_connect('localhost', $login['user'], $login['password'], $login['database'], 0, $login['socket'] ?? '');
        $made->set_charset('utf8mb4');
        // the same on every server; keys are compared to the letter
        $made->query("SET SESSION sql_mode='STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION', innodb_lock_wait_timeout=15,
            collation_connection='utf8mb4_bin'");
    } catch (mysqli_sql_exception $wrong) {
        error_log('Kate: ' . $wrong->getMessage());
        kate_fail(503, 'the database does not answer');
    }
    $db = $made;
    try {
        $there = (int) kate_meta('schema');
    } catch (mysqli_sql_exception $wrong) {
        if ($wrong->getCode() !== 1146) {       // no such table
            throw $wrong;
        }
        $there = 0;
    }
    if ($there < KATE_SCHEMA) {
        kate_schema($db, $there);
    }
    return $db;
}

function kate_schema(mysqli $db, int $there): void
{
    // two visitors at once: one makes the tables
    $db->query("SELECT GET_LOCK('kate_schema', 30)");
    $how = 'ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin';
    $plain = 'CHARACTER SET ascii COLLATE ascii_bin';
    foreach ([
        "meta (name VARCHAR(40) $plain PRIMARY KEY, value VARCHAR(190) NOT NULL)",
        "song (id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY, song_key VARCHAR(500) NOT NULL UNIQUE,
            artist VARCHAR(500) NOT NULL, title VARCHAR(500) NOT NULL, lang VARCHAR(12) NOT NULL DEFAULT '',
            also TEXT NOT NULL, versions TEXT NOT NULL, own TINYINT NOT NULL DEFAULT 0, bought TINYINT NOT NULL DEFAULT 0,
            loose TINYINT NOT NULL DEFAULT 0, sung TINYINT NOT NULL DEFAULT 0, clear TINYINT NOT NULL DEFAULT 0, nart VARCHAR(190) $plain NOT NULL DEFAULT '',
            ntit VARCHAR(190) $plain NOT NULL DEFAULT '', pop INT NOT NULL DEFAULT 0,
            cats SMALLINT UNSIGNED NOT NULL DEFAULT 0, KEY song_pop (pop))",
        "word (id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY, text VARCHAR(40) $plain NOT NULL UNIQUE,
            sound VARCHAR(48) $plain NOT NULL, KEY word_sound (sound))",
        "gram (gram VARCHAR(3) $plain NOT NULL, word INT UNSIGNED NOT NULL, PRIMARY KEY (gram, word))",
        "song_word (word INT UNSIGNED NOT NULL, song INT UNSIGNED NOT NULL, other TINYINT NOT NULL DEFAULT 0,
            PRIMARY KEY (word, song), KEY song_word_song (song))",
        "customer (id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY, name VARCHAR(190) NOT NULL UNIQUE,
            bought TINYINT NOT NULL DEFAULT 1, loose TINYINT NOT NULL DEFAULT 1, look MEDIUMTEXT NOT NULL,
            stamp INT NOT NULL DEFAULT 0, made INT UNSIGNED NOT NULL)",
        "code (hash CHAR(64) $plain PRIMARY KEY, customer INT UNSIGNED NOT NULL, expires INT UNSIGNED NOT NULL)",
        "player (id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY, customer INT UNSIGNED NOT NULL, name VARCHAR(190) NOT NULL,
            hash CHAR(64) $plain UNIQUE, room VARCHAR(12) $plain UNIQUE, made INT UNSIGNED NOT NULL,
            seen INT UNSIGNED NOT NULL DEFAULT 0, plays TINYINT NOT NULL DEFAULT 0, watched INT UNSIGNED NOT NULL DEFAULT 0,
            state MEDIUMTEXT NOT NULL, state_rev INT UNSIGNED NOT NULL DEFAULT 0, revoked TINYINT NOT NULL DEFAULT 0,
            KEY player_customer (customer))",
        "command (id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY, player INT UNSIGNED NOT NULL, data MEDIUMTEXT NOT NULL,
            at INT UNSIGNED NOT NULL, KEY command_player (player, id))",
        "request (id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY, customer INT UNSIGNED NOT NULL, artist VARCHAR(500) NOT NULL,
            title VARCHAR(500) NOT NULL, link VARCHAR(500) NOT NULL DEFAULT '', lyrics TEXT NOT NULL,
            state VARCHAR(12) $plain NOT NULL DEFAULT 'new', votes INT NOT NULL DEFAULT 1, at INT UNSIGNED NOT NULL,
            changed INT UNSIGNED NOT NULL, song INT UNSIGNED NULL, wish VARCHAR(8) $plain NOT NULL DEFAULT '', KEY request_customer (customer, state))",
        "fix (id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY, song_key VARCHAR(500) NOT NULL, customer INT UNSIGNED NOT NULL,
            timing MEDIUMTEXT NOT NULL, state VARCHAR(12) $plain NOT NULL DEFAULT 'new', at INT UNSIGNED NOT NULL,
            changed INT UNSIGNED NOT NULL, note VARCHAR(500) NOT NULL DEFAULT '', KEY fix_song (song_key, state))",
        "asked (customer INT UNSIGNED NOT NULL, song_key VARCHAR(500) NOT NULL, day CHAR(10) $plain NOT NULL,
            asked INT NOT NULL DEFAULT 0, sung INT NOT NULL DEFAULT 0, changed INT UNSIGNED NOT NULL,
            PRIMARY KEY (song_key, customer, day), KEY asked_changed (changed))",
        "missed (text VARCHAR(60) $plain NOT NULL, day CHAR(10) $plain NOT NULL, times INT NOT NULL DEFAULT 0,
            changed INT UNSIGNED NOT NULL, PRIMARY KEY (text, day), KEY missed_changed (changed))",
        "typed (text VARCHAR(80) $plain NOT NULL, song INT UNSIGNED NOT NULL, times INT NOT NULL DEFAULT 0,
            PRIMARY KEY (text, song))",
        "pace (who VARCHAR(40) $plain NOT NULL, slot INT UNSIGNED NOT NULL, times INT NOT NULL DEFAULT 0,
            PRIMARY KEY (who, slot))",
    ] as $table) {
        $db->query("CREATE TABLE IF NOT EXISTS $table $how");
    }
    // what an older database lacks
    if ($there === 1) {
        // 2: with the singer of the record, or without
        $db->query('ALTER TABLE song ADD COLUMN IF NOT EXISTS sung TINYINT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS clear TINYINT NOT NULL DEFAULT 0');
        $db->query("ALTER TABLE request ADD COLUMN IF NOT EXISTS wish VARCHAR(8) $plain NOT NULL DEFAULT ''");
        $db->query("UPDATE song SET sung = versions LIKE '%\"voice\":1%',
            clear = versions LIKE '%\"kind\":\"100\"%' OR versions LIKE '%\"kind\":\"cdg\"%'
                OR versions LIKE '%\"kind\":\"made\"%'");
        $db->query("UPDATE meta SET value=value+1 WHERE name='songs_rev'");
    }
    if ($there === 1 || $there === 2) {
        // 3: the kinds a guest can look through (film, live ...), as bits
        $db->query('ALTER TABLE song ADD COLUMN IF NOT EXISTS cats SMALLINT UNSIGNED NOT NULL DEFAULT 0');
    }
    // 4: with the singer softly too (song.clear = 2); the program sends those
    // a database made anew is another one: the program sends every song again
    kate_run("INSERT IGNORE INTO meta VALUES ('epoch', ?)", [bin2hex(random_bytes(8))], $db);
    kate_run("INSERT IGNORE INTO meta VALUES ('songs_rev', '1')", [], $db);
    kate_run("REPLACE INTO meta VALUES ('schema', ?)", [KATE_SCHEMA], $db);
    $db->query("SELECT RELEASE_LOCK('kate_schema')");
}

function kate_fail(int $code, string $why): never
{
    http_response_code($code);
    header('Content-Type: application/json');
    header('Cache-Control: no-store');
    echo json_encode(['error' => $why]);
    exit;
}

/** The rows of a question, or true when it asked for none. */
function kate_run(string $sql, array $values = [], ?mysqli $db = null): mysqli_result|bool
{
    static $made = [];
    $db ??= kate_db();
    $question = $made[$sql] ?? null;
    if ($question === null) {
        $question = $db->prepare($sql);
        // a question with a list of its own is not asked twice
        if (strlen($sql) < 1200 && count($made) < 80) {
            $made[$sql] = $question;
        }
    }
    $question->execute($values ? array_map(fn($value) => is_bool($value) ? (int) $value : $value, array_values($values)) : null);
    return $question->get_result() ?: true;
}

function kate_rows(string $sql, array $values = []): array
{
    $found = kate_run($sql, $values);
    $out = $found->fetch_all(MYSQLI_ASSOC);
    $found->free();
    return $out;
}

function kate_row(string $sql, array $values = []): ?array
{
    return kate_rows($sql, $values)[0] ?? null;
}

/** The number of the row just put in. */
function kate_new_id(): int
{
    return (int) kate_db()->insert_id;
}

function kate_song_count(): int
{
    return (int) kate_row('SELECT COUNT(*) AS n FROM song')['n'];
}

function kate_meta(string $key): string
{
    return (string) (kate_row('SELECT value FROM meta WHERE name=?', [$key])['value'] ?? '');
}

function kate_set_meta(string $key, string $value): void
{
    kate_run('INSERT INTO meta VALUES (?, ?) ON DUPLICATE KEY UPDATE value=VALUES(value)', [$key, $value]);
}

/** Changes when the list of songs of this customer does. */
function kate_rev(array $customer): string
{
    return KATE_SCHEMA . '.' . kate_meta('songs_rev') . '.' . $customer['bought'] . $customer['loose'];
}

function kate_songs_changed(): void
{
    kate_set_meta('songs_rev', (string) ((int) kate_meta('songs_rev') + 1));
}

/** At most $most times a $seconds for one asker; false: too often. */
function kate_pace(string $what, int $most, int $seconds): bool
{
    $who = $what . '|' . substr(hash('sha256', ($_SERVER['REMOTE_ADDR'] ?? '') . KT_MAIN_KEY_SHA256), 0, 16);
    $slot = intdiv(time(), $seconds) * $seconds;
    kate_run('INSERT INTO pace VALUES (?, ?, 1) ON DUPLICATE KEY UPDATE times=times+1', [$who, $slot]);
    return (int) kate_row('SELECT times FROM pace WHERE who=? AND slot=?', [$who, $slot])['times'] <= $most;
}

/** Once an hour: what is over goes. (The daily copy of the database on the
 *  storage is made by kt_server_setup.sh's own job.) */
function kate_tidy(): void
{
    $now = time();
    if ($now - (int) kate_meta('tidied') < 3600) {
        return;
    }
    kate_set_meta('tidied', (string) $now);
    kate_run('DELETE FROM pace WHERE slot < ?', [$now - 86400]);
    kate_run('DELETE FROM code WHERE expires < ?', [$now]);
    kate_run('DELETE FROM command WHERE at < ?', [$now - 600]);
    // the names of the singers are in the state of the evening: gone after a day
    kate_run("UPDATE player SET state='' WHERE seen < ? AND state != ''", [$now - 86400]);
}
