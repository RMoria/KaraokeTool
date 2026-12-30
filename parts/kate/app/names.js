// Kate: when two names are the same song - written the same way as the site
// does it (kate_plain in web/search.php).

const MORE = {'ø': 'o', 'æ': 'ae', 'œ': 'oe', 'ß': 'ss', 'đ': 'd', 'ł': 'l', 'ı': 'i', 'ĳ': 'ij'};

export function plain(text) {
    return String(text ?? '').toLowerCase().replace(/[øæœßđłıĳ]/g, (letter) => MORE[letter])
        .normalize('NFD').replace(/[\u0300-\u036f'’‘`]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
}

/** One name for a song on this computer: the site's numbers change when its
 *  database is made anew, the names do not. */
export function nameKey(artist, title) {
    return `${plain(artist)}|${plain(title)}`;
}

/** The key of one of its versions: with the singer of the record
 *  (``voice`` 1), him softly (2) or without (0). */
export function versionKey(song) {
    return nameKey(song.artist, song.title) + ['', '|sung', '|soft'][Number(song.voice) || 0];
}

/** The song a file is, by its name: "Artist - Title.mp4"; without what
 *  makers put behind it. */
export function songOfFile(name) {
    const text = String(name).replace(/\.[a-z0-9]{2,4}$/i, '').replace(/_/g, ' ')
        .replace(/\s*[([](?:official\s+)?(?:karaoke|instrumental|met tekst|with lyrics|lyrics|hd|4k)[^)\]]*[)\]]/gi, '').trim();
    const parts = text.split(/\s+[-–—]\s+/);
    return parts.length < 2 ? null : {artist: parts[0].trim(), title: parts.slice(1).join(' - ').trim()};
}
