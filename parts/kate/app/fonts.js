// Kate: the fonts from Google Fonts that are not here yet, each checked
// against its sum (fonts.json), so that a build is the same everywhere.

import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';

const PLACE = path.join(import.meta.dirname, '..', '..', '..', 'assets', 'fonts');
const list = JSON.parse(await fs.readFile(path.join(import.meta.dirname, 'fonts.json'), 'utf8'));
await fs.mkdir(PLACE, {recursive: true});
for (const [name, font] of Object.entries(list)) {
    const file = path.join(PLACE, name);
    if (await fs.access(file).then(() => true, () => false)) {
        continue;
    }
    const where = font.from.split('/').map(encodeURIComponent).join('/');
    const answer = await fetch(`https://raw.githubusercontent.com/google/fonts/main/${where}`);
    const data = Buffer.from(await answer.arrayBuffer());
    if (!answer.ok || createHash('sha256').update(data).digest('hex') !== font.sha256) {
        throw new Error(`${name}: not the font it was (${answer.status})`);
    }
    await fs.writeFile(file, data);
    console.log(name);
}
