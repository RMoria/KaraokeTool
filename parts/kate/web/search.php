<?php
/*
 * Kate: finding songs while somebody types. A database has no search that
 * forgives typing errors, so the words of the songs are kept with their
 * pairs of letters and with how they sound; search.js does the same in the
 * player, without the site.
 */
declare(strict_types=1);

const KATE_SMALL = ['the', 'de', 'het', 'een', 'a', 'an', 'and', 'en', 'feat', 'ft', 'und', 'la', 'le', 'los'];

function kate_plain(string $text): string
{
    $text = mb_strtolower($text, 'UTF-8');
    $text = strtr($text, ['ø' => 'o', 'æ' => 'ae', 'œ' => 'oe', 'ß' => 'ss', 'đ' => 'd', 'ł' => 'l',
                          '’' => "'", '‘' => "'", '`' => "'", 'ĳ' => 'ij']);
    $text = strtr($text, kate_accents());
    $text = str_replace("'", '', $text);
    return trim((string) preg_replace('/[^a-z0-9]+/', ' ', $text));
}

function kate_accents(): array
{
    static $table = null;
    if ($table === null) {
        $table = [];
        foreach (['a' => 'àáâãäåāăą', 'c' => 'çćĉċč', 'd' => 'ď', 'e' => 'èéêëēĕėęě', 'g' => 'ĝğġģ', 'h' => 'ĥ',
                  'i' => 'ìíîïĩīĭįı', 'j' => 'ĵ', 'k' => 'ķ', 'l' => 'ĺļľ', 'n' => 'ñńņň', 'o' => 'òóôõöōŏő',
                  'r' => 'ŕŗř', 's' => 'śŝşšș', 't' => 'ţťț', 'u' => 'ùúûüũūŭůűų', 'w' => 'ŵ', 'y' => 'ýÿŷ',
                  'z' => 'źżž'] as $plain => $letters) {
            foreach (mb_str_split($letters) as $letter) {
                $table[$letter] = $plain;
            }
        }
    }
    return $table;
}

/** How a word sounds, for Dutch ears: "kwien" and "queen" are the same. */
function kate_sound(string $word): string
{
    $steps = [['/ph/', 'f'], ['/th/', 't'], ['/qu/', 'kw'], ['/q/', 'k'], ['/x/', 'ks'], ['/sch/', 'sg'],
              ['/ch|gh/', 'g'], ['/ck/', 'k'], ['/c(?=[eiy])/', 's'], ['/c/', 'k'], ['/z/', 's'], ['/v/', 'f'],
              ['/ij|ei|ey|ai|ay|uy/', '1'], ['/au|ou|ow/', '2'], ['/oe|oo|uu|ew/', 'u'], ['/ie|ee|ea|y/', 'i'],
              ['/aa/', 'a'], ['/dt?$/', 't'], ['/(.)\1+/', '$1'], ['/(?<=.)h/', ''], ['/(?<=..)e$/', '']];
    foreach ($steps as [$from, $to]) {
        $word = (string) preg_replace($from, $to, $word);
    }
    return $word;
}

/** The pairs of letters of a word and of how it sounds (~), the beginning
 *  and the end too. */
function kate_grams(string $word): array
{
    $out = [];
    foreach (['' => '^' . $word . '$', '~' => '^' . kate_sound($word) . '$'] as $mark => $text) {
        for ($i = 0; $i < strlen($text) - 1; $i++) {
            $out[$mark . substr($text, $i, 2)] = true;
        }
    }
    return array_map('strval', array_keys($out));
}

/** Typing steps from one word to another; two letters swapped is one. */
function kate_distance(string $a, string $b): int
{
    $before = [];
    $row = range(0, strlen($b));
    for ($i = 1; $i <= strlen($a); $i++) {
        $older = $before;
        $before = $row;
        $row = [$i];
        for ($j = 1; $j <= strlen($b); $j++) {
            $same = $a[$i - 1] === $b[$j - 1] ? 0 : 1;
            $row[$j] = min($before[$j] + 1, $row[$j - 1] + 1, $before[$j - 1] + $same);
            if ($i > 1 && $j > 1 && $a[$i - 1] === $b[$j - 2] && $a[$i - 2] === $b[$j - 1]) {
                $row[$j] = min($row[$j], $older[$j - 2] + 1);
            }
        }
    }
    return $row[strlen($b)];
}

/** The words a song is found by: [word => 1 when it is another name]. */
function kate_words(string $artist, string $title, string $also): array
{
    $out = [];
    foreach ([[$artist, 0], [$title, 0], [$also, 1]] as [$text, $other]) {
        $words = array_filter(explode(' ', kate_plain($text)), 'strlen');
        foreach ($words as $word) {
            $out[$word] ??= $other;
        }
        // "AC/DC", "Q65", "U2": also as one word
        $words = array_values($words);
        for ($i = 0; $i < count($words) - 1; $i++) {
            if (strlen($words[$i]) <= 3 && strlen($words[$i + 1]) <= 3) {
                $out[$words[$i] . $words[$i + 1]] ??= 1;
            }
        }
    }
    return $out;
}

function kate_index_song(int $id, string $artist, string $title, string $also): void
{
    static $known = [];
    kate_run('DELETE FROM song_word WHERE song=?', [$id]);
    foreach (kate_words($artist, $title, $also) as $word => $other) {
        $word = (string) $word;
        if (strlen($word) > 40) {
            continue;
        }
        if (!isset($known[$word])) {
            $row = kate_row('SELECT id FROM word WHERE text=?', [$word]);
            if ($row === null) {
                kate_run('INSERT INTO word (text, sound) VALUES (?, ?)', [$word, kate_sound($word)]);
                $row = ['id' => kate_new_id()];
                foreach (kate_grams($word) as $gram) {
                    kate_run('INSERT IGNORE INTO gram VALUES (?, ?)', [$gram, $row['id']]);
                }
            }
            $known[$word] = (int) $row['id'];
        }
        kate_run('INSERT IGNORE INTO song_word VALUES (?, ?, ?)', [$known[$word], $id, $other]);
    }
}

/** What a customer may see of the songs, in SQL. */
function kate_allowed(array $customer): string
{
    return '(s.own=1' . ($customer['bought'] ? ' OR s.bought=1' : '')
        . ($customer['loose'] ? ' OR s.loose=1' : '') . ')';
}

/** In SQL, how a customer may have a song: 0 without the singer of the
 *  record, 2 only with him, 1 as he likes, 3 also with him softly. */
function kate_way(array $customer): string
{
    return 'CASE WHEN s.sung=0 THEN 0 WHEN s.clear=2 THEN 3 WHEN s.clear=1' . ($customer['bought'] ? ' OR s.bought=1' : '')
        . ($customer['loose'] ? ' OR s.loose=1' : '') . ' THEN 1 ELSE 2 END AS way';
}

function kate_brief(array $song): array
{
    return ['way' => (int) ($song['way'] ?? 0), 'id' => (int) $song['id'], 'artist' => $song['artist'], 'title' => $song['title'],
            'lang' => $song['lang'], 'pop' => (int) $song['pop']];
}

/** The typed words with their fitting words: exact and beginning with
 *  first; [[ids], ...] or null when a word fits nothing. */
function kate_word_sets(array $words): ?array
{
    $sets = [];
    foreach ($words as $word) {
        $found = kate_rows('SELECT id FROM word WHERE text >= ? AND text < ? LIMIT 2000', [$word, $word . '{']);
        if (!$found && strlen($word) >= 4) {
            $found = kate_rows("SELECT id FROM word WHERE text LIKE ? LIMIT 300", ['%' . $word . '%']);
        }
        if (!$found) {
            return null;
        }
        $sets[] = array_column($found, 'id');
    }
    return $sets;
}

/** The songs in which every set has a word, best first. */
function kate_songs_of(array $sets, array $customer, string $lang, string $typed, int $most, int $cat = 0): array
{
    if (!$sets) {
        return [];
    }
    usort($sets, fn($a, $b) => count($a) <=> count($b));
    // the songs of the rarest word, and of those the ones that have a word of
    // every other set (INTERSECT took the server a quarter of a second)
    $first = implode(',', array_map('intval', array_shift($sets)));
    $also = '';
    foreach ($sets as $set) {
        $also .= ' AND (SELECT 1 FROM song_word x WHERE x.song=s.id AND x.word IN ('
            . implode(',', array_map('intval', $set)) . ') LIMIT 1) = 1';
    }
    $sql = "SELECT s.*, " . kate_way($customer) . " FROM (SELECT DISTINCT song FROM song_word WHERE word IN ($first)) f JOIN song s ON s.id=f.song WHERE "
        . kate_allowed($customer) . $also . ($lang !== '' ? ' AND s.lang=?' : '') . kate_kind($cat)
        . ' ORDER BY (s.ntit = ?) DESC, (s.ntit >= ? AND s.ntit < ?) + (s.nart >= ? AND s.nart < ?) DESC,'
        . ' s.pop DESC, s.own DESC, s.nart, s.ntit LIMIT ' . $most;
    $end = $typed . '{';
    return kate_rows($sql, [...($lang !== '' ? [$lang] : []), $typed, $typed, $end, $typed, $end]);
}

/** In SQL: only the songs of a kind (a bit of ``cats``; 0: every one). */
function kate_kind(int $cat): string
{
    return $cat > 0 ? ' AND (s.cats & ' . $cat . ') <> 0' : '';
}

/** The words that look or sound like $word: [id => [cost, how]]. */
function kate_alike(string $word): array
{
    $out = [];
    foreach (kate_rows('SELECT id, text FROM word WHERE sound=? LIMIT 60', [kate_sound($word)]) as $row) {
        $out[(int) $row['id']] = [$row['text'] === $word ? 0.0 : 0.6, $row['text'] === $word ? 'same' : 'sound'];
    }
    foreach (kate_rows('SELECT id FROM word WHERE text >= ? AND text < ? LIMIT 200', [$word, $word . '{']) as $row) {
        $out[(int) $row['id']] ??= [0.1, 'same'];
    }
    $grams = kate_grams($word);
    $marks = implode(',', array_fill(0, count($grams), '?'));
    $near = kate_rows("SELECT w.id, w.text, w.sound, COUNT(*) AS n FROM gram g JOIN word w ON w.id=g.word
        WHERE g.gram IN ($marks) GROUP BY g.word ORDER BY n DESC, ABS(LENGTH(w.text) - "
        . strlen($word) . ') LIMIT 250', $grams);
    $heard = kate_sound($word);
    $most = strlen($word) >= 8 ? 3 : (strlen($word) >= 5 ? 2 : 1);
    foreach ($near as $row) {
        $text = (string) $row['text'];
        $steps = kate_distance($word, $text);
        // still typing: the beginning of a longer word
        if (strlen($text) > strlen($word) + 1 && strlen($word) >= 4) {
            $steps = min($steps, kate_distance($word, substr($text, 0, strlen($word))) + 0.5);
        }
        // heard right, written otherwise: "bietels"
        if (strlen($heard) >= 5) {
            $steps = min($steps, kate_distance($heard, (string) $row['sound']) + 0.7);
        }
        if ($steps <= $most) {
            $cost = $steps * ($text[0] === $word[0] ? 1.0 : 1.4);
            if (!isset($out[(int) $row['id']]) || $out[(int) $row['id']][0] > $cost) {
                $out[(int) $row['id']] = [$cost, 'typing'];
            }
        }
    }
    uasort($out, fn($a, $b) => $a[0] <=> $b[0]);
    return array_slice($out, 0, 40, true);
}

/** More when what was typed is the whole name or the whole title. */
function kate_named(array $song, string $typed): float
{
    foreach ([$song['nart'], $song['ntit']] as $name) {
        if ($name !== '' && abs(strlen($name) - strlen($typed)) <= 2
                && kate_distance(kate_sound($name), kate_sound($typed)) <= 1) {
            return 1.0;
        }
    }
    return 0.0;
}

/** Four songs that look like what was typed, of different kinds. */
function kate_maybe(array $words, array $customer, string $lang, string $typed, array $not, int $most = 4, int $cat = 0): array
{
    $score = [];
    $how = [];
    $fits = [];
    foreach ($words as $word) {
        $alike = kate_alike($word);
        if (!$alike) {
            continue;
        }
        $ids = implode(',', array_keys($alike));
        $per = [];
        foreach (kate_rows("SELECT song, word, other FROM song_word WHERE word IN ($ids) LIMIT 20000") as $row) {
            [$cost, $kind] = $alike[(int) $row['word']];
            $worth = (3.2 - $cost) * min(1.6, 0.4 + strlen($word) / 6);
            $song = (int) $row['song'];
            if ($worth > ($per[$song] ?? 0)) {
                $per[$song] = $worth;
                if ($kind !== 'same' || $row['other']) {
                    $how[$song] = $row['other'] ? 'name' : $kind;
                }
            }
        }
        foreach ($per as $song => $worth) {
            $score[$song] = ($score[$song] ?? 0) + $worth;
            $fits[$song] = ($fits[$song] ?? 0) + 1;
        }
    }
    // what people chose after typing this counts most
    foreach (kate_rows('SELECT song, times FROM typed WHERE text=? ORDER BY times DESC LIMIT 4', [$typed]) as $row) {
        if ($row['times'] >= 2) {
            $score[(int) $row['song']] = 1000 + $row['times'];
            $how[(int) $row['song']] = 'learned';
            $fits[(int) $row['song']] = count($words);
        }
    }
    $need = count($words) > 2 ? count($words) - 1 : count($words);
    $fitting = array_filter($score, fn($song) => $fits[$song] >= $need && !isset($not[$song]), ARRAY_FILTER_USE_KEY);
    // one of the words is then better than nothing
    $score = $fitting || $not ? $fitting : $score;
    arsort($score);
    $rows = [];
    foreach (array_slice(array_keys($score), 0, 120) as $song) {
        $row = kate_row('SELECT s.*, ' . kate_way($customer) . ' FROM song s WHERE id=? AND ' . kate_allowed($customer) . kate_kind($cat), [$song]);
        if ($row !== null && ($lang === '' || $row['lang'] === $lang)) {
            $row['score'] = $score[$song] + min(1.2, log(1 + (int) $row['pop']) / 4)
                + kate_named($row, $typed);
            $row['how'] = $how[$song] ?? 'typing';
            $rows[] = $row;
        }
    }
    usort($rows, fn($a, $b) => $b['score'] <=> $a['score']);
    return array_map(fn($row) => kate_brief($row) + ['how' => $row['how']], kate_mix($rows, $most));
}

/** The best ones, but not four times the same artist or title. */
function kate_mix(array $rows, int $most): array
{
    $out = [];
    $seen = [];
    foreach ([1, 2, 99] as $times) {
        foreach ($rows as $number => $row) {
            if (count($out) >= $most) {
                return array_values($out);
            }
            if (isset($out[$number]) || ($seen['a' . $row['nart']] ?? 0) >= $times
                    || ($seen['t' . $row['ntit']] ?? 0) >= $times) {
                continue;
            }
            $out[$number] = $row;
            $seen['a' . $row['nart']] = ($seen['a' . $row['nart']] ?? 0) + 1;
            $seen['t' . $row['ntit']] = ($seen['t' . $row['ntit']] ?? 0) + 1;
        }
    }
    return array_values($out);
}

/** {hits, maybe, popular}: what fits, what looks like it, and when there
 *  is neither what is sung most. */
function kate_search(string $typed, string $lang, array $customer, int $most = 40, int $cat = 0): array
{
    $plain = substr(kate_plain($typed), 0, 80);
    if ($plain === '') {
        return ['hits' => [], 'maybe' => [], 'popular' => kate_popular($customer, $lang, $cat ? 60 : 20, $cat)];
    }
    $every = array_slice(explode(' ', $plain), 0, 8);
    $words = array_values(array_filter($every, fn($word) => !in_array($word, KATE_SMALL, true))) ?: $every;
    $words = array_values(array_unique($words));
    if (strlen($plain) < 2) {
        return ['hits' => [], 'maybe' => [], 'popular' => []];
    }
    $sets = kate_word_sets($words);
    $hits = $sets === null ? [] : kate_songs_of($sets, $customer, $lang, $plain, $most, $cat);
    $maybe = [];
    if (count($hits) < 4 && strlen($plain) >= 3) {
        $maybe = kate_maybe($words, $customer, $lang, $plain, array_flip(array_column($hits, 'id')), 4, $cat);
    }
    return ['hits' => array_map('kate_brief', $hits), 'maybe' => $maybe,
            'popular' => $hits || $maybe ? [] : kate_popular($customer, $lang, 4, $cat)];
}

function kate_popular(array $customer, string $lang, int $most, int $cat = 0): array
{
    $sql = 'SELECT s.*, ' . kate_way($customer) . ' FROM song s WHERE s.pop > 0 AND ' . kate_allowed($customer)
        . ($lang !== '' ? ' AND s.lang=?' : '') . kate_kind($cat) . ' ORDER BY s.pop DESC LIMIT ' . $most;
    return array_map('kate_brief', kate_rows($sql, $lang !== '' ? [$lang] : []));
}
