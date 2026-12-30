<?php
/*
 * Kate: the owner's page - the customers with what they may play and how
 * their screen looks, their players, the requests and the better lyrics.
 */
declare(strict_types=1);

const KATE_COLOURS = ['before' => '#ffffff', 'vocal' => '#3cb043', 'after' => '#9e9e9e', 'back' => '#0a0a0e'];
const KATE_IMAGES = ['image/jpeg', 'image/png', 'image/webp'];

function kate_tr(string $key): string
{
    static $texts = null;
    $texts ??= [
        'nl' => ['title' => 'Kate: klanten', 'back' => 'Terug naar het beheer', 'songs' => 'liedjes in de database',
            'new' => 'Nieuwe klant', 'name' => 'Naam', 'make' => 'Maken', 'may' => 'Mag afspelen',
            'bought' => "gekochte video's", 'loose' => "losse video's", 'keep' => 'Bewaren', 'look' => 'Uiterlijk',
            'background' => 'Achtergrond (jpg, png of webp)', 'no_background' => 'Achtergrond weghalen', 'no_layout' => 'Bewaarde indeling van de vensters weghalen', 'font' => 'Lettertype',
            'before' => 'Tekst', 'vocal' => 'Wordt gezongen', 'after' => 'Gezongen', 'back_colour' => 'Achtergrondkleur',
            'players' => 'Afspelers', 'seen' => 'gezien', 'revoke' => 'Intrekken', 'code' => 'Koppelcode maken',
            'code_is' => 'Koppelregel voor %s (een keer te gebruiken, een dag geldig):', 'code_page' => 'Pagina voor de klant, met het installatiebestand en deze regel',
            'requests' => 'Aanvragen', 'yes' => 'Laten maken', 'no' => 'Afwijzen', 'fixes' => 'Verbeterde teksten',
            'fix_note' => 'De klant die de tekst verbeterde ziet hem meteen; na goedkeuren geldt hij voor iedereen.',
            'ok' => 'Goedkeuren', 'none' => 'Geen', 'kept' => 'Bewaard.', 'top' => 'Het meest gevraagd',
            'missed' => 'Vergeefs gezocht', 'asked' => 'gevraagd', 'sung' => 'gezongen', 'exists' => 'Die naam bestaat al.',
            'delete' => 'Klant verwijderen', 'delete_ask' => 'Klant met al zijn afspelers verwijderen?',
            'bad_image' => 'Geen bruikbare afbeelding (hoogstens 8 MB).', 'media_away' => 'De opslag met de muziek is niet bereikbaar.',
            'wish_karaoke' => 'karaoke', 'wish_sung' => 'met zang', 'state_new' => 'nieuw', 'state_approved' => 'wacht op KaraokeTool', 'state_making' => 'wordt gemaakt',
            'state_done' => 'klaar', 'state_refused' => 'afgewezen', 'old' => 'was', 'now' => 'wordt'],
        'en' => ['title' => 'Kate: customers', 'back' => 'Back to the management', 'songs' => 'songs in the database',
            'new' => 'New customer', 'name' => 'Name', 'make' => 'Make', 'may' => 'May play',
            'bought' => 'bought videos', 'loose' => 'loose videos', 'keep' => 'Keep', 'look' => 'Look',
            'background' => 'Background (jpg, png or webp)', 'no_background' => 'Remove the background', 'no_layout' => 'Remove the kept layout of the windows', 'font' => 'Font',
            'before' => 'Text', 'vocal' => 'Being sung', 'after' => 'Sung', 'back_colour' => 'Background colour',
            'players' => 'Players', 'seen' => 'seen', 'revoke' => 'Revoke', 'code' => 'Make a coupling code',
            'code_is' => 'Coupling line for %s (to use once, valid for a day):', 'code_page' => 'Page for the customer, with the installer and this line',
            'requests' => 'Requests', 'yes' => 'Have it made', 'no' => 'Refuse', 'fixes' => 'Better lyrics',
            'fix_note' => 'The customer who made the lyrics better sees them at once; approved they count for everyone.',
            'ok' => 'Approve', 'none' => 'None', 'kept' => 'Kept.', 'top' => 'Asked most',
            'missed' => 'Looked for in vain', 'asked' => 'asked', 'sung' => 'sung', 'exists' => 'That name is there already.',
            'delete' => 'Remove customer', 'delete_ask' => 'Remove the customer with all his players?',
            'bad_image' => 'No usable picture (at most 8 MB).', 'media_away' => 'The storage with the music cannot be reached.',
            'wish_karaoke' => 'karaoke', 'wish_sung' => 'with singer', 'state_new' => 'new', 'state_approved' => 'waits for KaraokeTool', 'state_making' => 'being made',
            'state_done' => 'ready', 'state_refused' => 'refused', 'old' => 'was', 'now' => 'becomes']];
    if (is_string(kate_notes()[$key] ?? null)) {
        return kate_notes()[$key];
    }
    $lang = str_starts_with(strtolower($_SERVER['HTTP_ACCEPT_LANGUAGE'] ?? 'nl'), 'en') ? 'en' : 'nl';
    return $texts[$lang][$key] ?? $key;
}

/** The fonts the player has (names.json). */
function kate_fonts(): array
{
    return array_values(array_filter((array) (kate_notes()['fonts'] ?? []), 'is_string'));
}

/** What KaraokeTool wrote down for this page: how the owner calls the
 *  videos he bought, and the fonts of the player. */
function kate_notes(): array
{
    static $named = null;
    return $named ??= json_decode((string) @file_get_contents(__DIR__ . '/names.json'), true) ?: [];
}

function kate_form(string $do, int $id, string $inside, string $more = ''): string
{
    return '<form method="post" ' . $more . '><input type="hidden" name="do" value="' . $do . '"><input type="hidden" name="id" value="'
        . $id . '">' . $inside . '</form>';
}

function kate_button(string $do, int $id, string $label, string $more = ''): string
{
    return kate_form($do, $id, '<button>' . kate_h($label) . '</button>', 'class="b" ' . $more);
}

/** What the owner did on the page; the words to show for it (html). */
function kate_manage_do(): string
{
    $id = (int) ($_POST['id'] ?? 0);
    $customer = kate_customer($id);
    $changed = fn() => kate_run('UPDATE customer SET stamp=stamp+1 WHERE id=?', [$id]);
    switch ((string) ($_POST['do'] ?? '')) {
        case 'new':
            $name = kate_text($_POST['name'] ?? '', 60);
            if ($name === '') {
                return '';
            }
            if (kate_row('SELECT id FROM customer WHERE name=?', [$name]) !== null) {
                return kate_h(kate_tr('exists'));
            }
            kate_run('INSERT INTO customer (name, look, made) VALUES (?, ?, ?)',
                [$name, json_encode(['font' => 'TitanOne-Regular'] + KATE_COLOURS), time()]);
            return kate_h(kate_tr('kept'));
        case 'delete':
            if ($customer !== null && !empty($_POST['sure'])) {
                kate_run('DELETE FROM player WHERE customer=?', [$id]);
                kate_run('DELETE FROM code WHERE customer=?', [$id]);
                kate_run('DELETE FROM customer WHERE id=?', [$id]);
                @unlink(KT_KATE_DIR . '/background_' . $id);
            }
            return '';
        case 'keep':
            if ($customer === null) {
                return '';
            }
            $look = $customer['look'];
            foreach (array_keys(KATE_COLOURS) as $colour) {
                $given = (string) ($_POST[$colour] ?? '');
                if (preg_match('/^#[0-9a-fA-F]{6}$/', $given)) {
                    $look[$colour] = $given;
                }
            }
            if (in_array($_POST['font'] ?? '', kate_fonts(), true)) {
                $look['font'] = $_POST['font'];
            }
            if (!empty($_POST['no_layout'])) {
                unset($look['layout']);
            }
            $file = KT_KATE_DIR . '/background_' . $id;
            if (!empty($_POST['no_background'])) {
                @unlink($file);
                unset($look['background']);
            }
            $given = $_FILES['background'] ?? null;
            $wrong = '';
            if (is_array($given) && ($given['error'] ?? 4) !== UPLOAD_ERR_NO_FILE) {
                $info = $given['error'] === UPLOAD_ERR_OK ? @getimagesize($given['tmp_name']) : false;
                if ($info && in_array($info['mime'], KATE_IMAGES, true) && $given['size'] <= 8 * 1024 * 1024
                        && move_uploaded_file($given['tmp_name'], $file)) {
                    $look['background'] = $info['mime'];
                } else {
                    $wrong = kate_tr('bad_image');
                }
            }
            kate_run('UPDATE customer SET bought=?, loose=?, look=? WHERE id=?',
                [(int) !empty($_POST['bought']), (int) !empty($_POST['loose']), json_encode($look), $id]);
            $changed();
            return kate_h($wrong ?: kate_tr('kept'));
        case 'code':
            if ($customer === null) {
                return '';
            }
            $code = kate_secret(8);
            kate_run('INSERT INTO code VALUES (?, ?, ?)', [hash('sha256', $code), $id, time() + 86400]);
            return kate_h(sprintf(kate_tr('code_is'), $customer['name'])) . '<br><b class="code">' . kate_h(kate_line($code)) . '</b><br><a href="?app=' . $code . '">'
                . kate_h(kate_tr('code_page')) . '</a>';
        case 'revoke':
            kate_run("UPDATE player SET revoked=1, room=NULL, state='' WHERE id=?", [$id]);
            return kate_h(kate_tr('kept'));
        case 'request_yes':
        case 'request_no':
            kate_run("UPDATE request SET state=?, changed=? WHERE id=? AND state IN ('new', 'approved')",
                [$_POST['do'] === 'request_yes' ? 'approved' : 'refused', time(), $id]);
            return kate_h(kate_tr('kept'));
        case 'fix_yes':
        case 'fix_no':
            $fix = kate_row('SELECT song_key FROM fix WHERE id=?', [$id]);
            if ($fix !== null && $_POST['do'] === 'fix_yes') {
                kate_run("UPDATE fix SET state='old' WHERE song_key=? AND state='ok'", [$fix['song_key']]);
            }
            kate_run('UPDATE fix SET state=?, changed=? WHERE id=?', [$_POST['do'] === 'fix_yes' ? 'ok' : 'no', time(), $id]);
            return kate_h(kate_tr('kept'));
    }
    return '';
}

/** The lines of a timing as plain text. */
function kate_lines(string $timing): array
{
    $data = json_decode($timing, true);
    return array_map(fn($line) => implode(' ', array_column((array) ($line['words'] ?? []), 'text')), (array) ($data['lines'] ?? []));
}

function kate_manage(): never
{
    // KaraokeTool's settings open the page with the key once; then a cookie
    // has it, as on the page above
    $key = trim((string) ($_GET['k'] ?? ''));
    if ($key !== '' && hash_equals(KT_MAIN_KEY_SHA256, hash('sha256', $key))) {
        setcookie('kt_key', $key, ['expires' => time() + 86400 * 90,
            'path' => rtrim(dirname($_SERVER['SCRIPT_NAME'], 2), '/') . '/',
            'secure' => !empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off', 'httponly' => true, 'samesite' => 'Lax']);
        header('Location: ./?beheer');
        exit;
    }
    if (!kate_main()) {
        http_response_code(404);
        echo "<!DOCTYPE html>\n<html><head><title>404 Not Found</title></head><body><h1>Not Found</h1></body></html>\n";
        exit;
    }
    $origin = (string) ($_SERVER['HTTP_ORIGIN'] ?? '');
    $note = '';
    if (($_SERVER['REQUEST_METHOD'] ?? '') === 'POST'
            && ($origin === '' || parse_url($origin, PHP_URL_HOST) === explode(':', $_SERVER['HTTP_HOST'] ?? '')[0])) {
        $note = kate_manage_do();
    }
    kate_tidy();
    $t = fn(string $key): string => kate_h(kate_tr($key));
    header('Content-Type: text/html; charset=utf-8');
    header('Cache-Control: no-store');
    echo '<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        . '<title>' . $t('title') . '</title><style>'
        . ':root{color-scheme:light dark}body{font-family:Segoe UI,system-ui,sans-serif;margin:0 auto;padding:16px;max-width:960px;background:Canvas;color:CanvasText}'
        . 'section{border:1px solid #8885;border-radius:10px;padding:14px 16px;margin:0 0 16px}h2{margin:0 0 8px;font-size:1.2em}h3{font-size:1em;margin:14px 0 6px}'
        . 'label{display:inline-block;margin:4px 14px 4px 0}button{padding:6px 12px}form.b{display:inline}table{border-collapse:collapse;width:100%}'
        . 'td{border-bottom:1px solid #8884;padding:5px 6px}.note{background:#3cb04333;border-radius:8px;padding:10px 14px}.code{font-size:1.2em;user-select:all;overflow-wrap:anywhere}'
        . '.small{opacity:.7;font-size:.9em}del{color:#c33}ins{color:#282;text-decoration:none}</style></head><body>'
        . '<h1>' . $t('title') . '</h1><p><a href="../index.php?a=beheer">' . $t('back') . '</a> &middot; Kate ' . kate_h(kate_app()['version'] ?? '-') . ' &middot; '
        . number_format(kate_song_count(), 0, ',', '.') . ' ' . $t('songs') . '</p>';
    if (!is_dir(KT_KATE_MEDIA)) {
        echo '<p class="note">' . $t('media_away') . '</p>';
    }
    if ($note !== '') {
        echo '<p class="note">' . $note . '</p>';
    }
    foreach (kate_rows('SELECT id FROM customer ORDER BY name') as $row) {
        kate_manage_customer(kate_customer((int) $row['id']));
    }
    echo '<section><h2>' . $t('new') . '</h2>' . kate_form('new', 0, $t('name')
        . ': <input name="name" required maxlength="60"> <button>' . $t('make') . '</button>') . '</section>';
    kate_manage_work();
    echo '</body></html>';
    exit;
}

function kate_manage_customer(array $customer): void
{
    $t = fn(string $key): string => kate_h(kate_tr($key));
    $id = (int) $customer['id'];
    $look = $customer['look'] + KATE_COLOURS;
    $fonts = '';
    foreach (kate_fonts() as $font) {
        $fonts .= '<option' . ($font === ($look['font'] ?? '') ? ' selected' : '') . '>' . kate_h($font) . '</option>';
    }
    $colours = '';
    foreach (['before' => 'before', 'vocal' => 'vocal', 'after' => 'after', 'back' => 'back_colour'] as $colour => $label) {
        $colours .= '<label>' . $t($label) . ' <input type="color" name="' . $colour . '" value="' . kate_h($look[$colour]) . '"></label>';
    }
    echo '<section><h2>' . kate_h($customer['name']) . '</h2>' . kate_form('keep', $id,
        '<h3>' . $t('may') . '</h3><label><input type="checkbox" name="bought" value="1"' . ($customer['bought'] ? ' checked' : '') . '> '
        . $t('bought') . '</label><label><input type="checkbox" name="loose" value="1"' . ($customer['loose'] ? ' checked' : '') . '> '
        . $t('loose') . '</label><h3>' . $t('look') . '</h3><label>' . $t('background') . ' <input type="file" name="background" accept="'
        . implode(',', KATE_IMAGES) . '"></label>' . (isset($look['background']) ? '<label><input type="checkbox" name="no_background" value="1"> '
        . $t('no_background') . '</label>' : '') . '<br><label>' . $t('font') . ' <select name="font">' . $fonts . '</select></label>' . $colours
        . (isset($look['layout']) ? '<br><label><input type="checkbox" name="no_layout" value="1"> ' . $t('no_layout') . '</label>' : '')
        . '<br><button>' . $t('keep') . '</button>', 'enctype="multipart/form-data"');
    echo '<h3>' . $t('players') . '</h3><table>';
    foreach (kate_rows('SELECT * FROM player WHERE customer=? AND revoked=0 ORDER BY seen DESC', [$id]) as $player) {
        echo '<tr><td>' . kate_h($player['name']) . '</td><td>' . ($player['seen'] ? $t('seen') . ' ' . date('Y-m-d H:i', (int) $player['seen']) : '')
            . '</td><td>' . kate_button('revoke', (int) $player['id'], kate_tr('revoke')) . '</td></tr>';
    }
    echo '</table><p>' . kate_button('code', $id, kate_tr('code')) . ' ' . kate_form('delete', $id,
        '<label class="small"><input type="checkbox" name="sure" value="1" required> ' . $t('delete_ask') . '</label><button>' . $t('delete')
        . '</button>', 'class="b"') . '</p></section>';
}

/** The requests, the better lyrics and the counts of every customer. */
function kate_manage_work(): void
{
    $t = fn(string $key): string => kate_h(kate_tr($key));
    echo '<section><h2>' . $t('requests') . '</h2><table>';
    $rows = kate_rows("SELECT r.*, c.name AS who FROM request r LEFT JOIN customer c ON c.id=r.customer
        WHERE r.changed > ? ORDER BY r.state='new' DESC, r.id DESC LIMIT 60", [time() - 86400 * 60]);
    foreach ($rows as $row) {
        echo '<tr><td>' . kate_h($row['artist'] . ' - ' . $row['title']) . ($row['link'] !== '' ? ' <a href="' . kate_h($row['link'])
            . '" rel="noreferrer">link</a>' : '')
            . ($row['wish'] !== '' ? ' <span class="small">(' . $t('wish_' . $row['wish']) . ')</span>' : '') . '</td><td>' . (int) $row['votes'] . '&times;</td><td>' . kate_h($row['who']) . '</td><td>'
            . $t('state_' . $row['state']) . '</td><td>' . ($row['state'] === 'new' ? kate_button('request_yes', (int) $row['id'], kate_tr('yes'))
            . ' ' . kate_button('request_no', (int) $row['id'], kate_tr('no')) : '') . '</td></tr>';
    }
    echo '</table>' . ($rows ? '' : '<p>' . $t('none') . '</p>') . '</section><section><h2>' . $t('fixes') . '</h2><p class="small">'
        . $t('fix_note') . '</p>';
    $fixes = kate_rows("SELECT f.*, s.id AS song, s.artist, s.title, s.versions, c.name AS who FROM fix f LEFT JOIN song s ON s.song_key=f.song_key
        LEFT JOIN customer c ON c.id=f.customer WHERE f.state IN ('new', 'guest') ORDER BY f.id LIMIT 30");
    foreach ($fixes as $fix) {
        $before = [];
        foreach (json_decode((string) $fix['versions'], true) ?: [] as $version) {
            $name = (string) ($version['parts']['timing'] ?? '');
            if ($name !== '') {
                $before = kate_lines((string) @file_get_contents(KT_KATE_MEDIA . '/' . $name));
                break;
            }
        }
        $after = kate_lines((string) $fix['timing']);
        echo '<h3>' . kate_h($fix['artist'] . ' - ' . $fix['title']) . ' <span class="small">(' . kate_h($fix['who']) . ')</span></h3>';
        foreach ($after as $number => $line) {
            if (($before[$number] ?? '') !== $line) {
                echo '<div><del>' . kate_h($before[$number] ?? '') . '</del> &rarr; <ins>' . kate_h($line) . '</ins></div>';
            }
        }
        echo '<p>' . kate_button('fix_yes', (int) $fix['id'], kate_tr('ok')) . ' ' . kate_button('fix_no', (int) $fix['id'], kate_tr('no')) . '</p>';
    }
    echo ($fixes ? '' : '<p>' . $t('none') . '</p>') . '</section><section><h2>' . $t('top') . '</h2><table>';
    foreach (kate_rows('SELECT s.artist, s.title, SUM(a.asked) AS asked, SUM(a.sung) AS sung FROM asked a JOIN song s ON s.song_key=a.song_key
            GROUP BY a.song_key ORDER BY SUM(a.asked) + SUM(a.sung) DESC LIMIT 25') as $row) {
        echo '<tr><td>' . kate_h($row['artist'] . ' - ' . $row['title']) . '</td><td>' . (int) $row['asked'] . '&times; ' . $t('asked')
            . '</td><td>' . (int) $row['sung'] . '&times; ' . $t('sung') . '</td></tr>';
    }
    echo '</table></section><section><h2>' . $t('missed') . '</h2><p>';
    foreach (kate_rows('SELECT text, SUM(times) AS n FROM missed GROUP BY text ORDER BY n DESC LIMIT 40') as $row) {
        echo kate_h($row['text']) . ' <span class="small">(' . (int) $row['n'] . '&times;)</span> &nbsp; ';
    }
    echo '</p></section>';
}
