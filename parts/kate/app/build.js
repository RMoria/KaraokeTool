// Kate: puts the program together.
//
//   node build.js screens     only made/app (what "npm start" runs)
//   node build.js             made/Kate-win32-x64 and, with makensis there,
//                             made/Kate-Setup-<version>.exe and made/kate.json
//
// The screens are the program's own (screens/) and three files it shares
// with the page for the guests (../web). No network but npm's own packages
// and the Electron that belongs to them.

import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';

const HERE = import.meta.dirname;
const MADE = path.join(HERE, 'made');
const APP = path.join(MADE, 'app');
const FONTS = path.join(HERE, '..', '..', '..', 'assets', 'fonts');
const about = JSON.parse(await fs.readFile(path.join(HERE, 'package.json'), 'utf8'));

async function screens() {
    await fs.rm(APP, {recursive: true, force: true});
    await fs.cp(path.join(HERE, 'screens'), path.join(APP, 'screens'), {recursive: true});
    for (const name of ['tools.js', 'texts.js', 'kate.css', 'icon-192.png']) {
        await fs.copyFile(path.join(HERE, '..', 'web', name), path.join(APP, 'screens', name));
    }
    await fs.copyFile(path.join(HERE, 'names.js'), path.join(APP, 'screens', 'names.js'));
    await fs.mkdir(path.join(APP, 'screens', 'fonts'));
    for (const name of await fs.readdir(FONTS)) {
        if (/\.ttf$|^LICENSE/.test(name)) {
            await fs.copyFile(path.join(FONTS, name), path.join(APP, 'screens', 'fonts', name));
        }
    }
    for (const name of ['main.js', 'preload.cjs', 'depot.js', 'names.js', 'couple.js', 'icon.png', 'LICENSES.md']) {
        await fs.copyFile(path.join(HERE, name), path.join(APP, name));
    }
    const {name, productName, version, description, author, license, type, main} = about;
    await fs.writeFile(path.join(APP, 'package.json'), JSON.stringify({name, productName, version, description, author, license, type, main}, null, 2));
}

async function program() {
    const {packager} = await import('@electron/packager');
    const {flipFuses, FuseVersion, FuseV1Options} = await import('@electron/fuses');
    const [folder] = await packager({
        dir: APP, out: MADE, overwrite: true, platform: 'win32', arch: 'x64', electronVersion: about.devDependencies.electron,
        electronZipDir: process.env.KATE_ELECTRON || undefined, asar: true, prune: false, icon: path.join(HERE, 'icon.ico'),
        appCopyright: `Copyright (c) 2026 ${about.author}`,
        win32metadata: {CompanyName: about.author, FileDescription: 'Kate', ProductName: 'Kate', InternalName: 'Kate', OriginalFilename: 'Kate.exe'},
    });
    // Kate.exe is Kate, not a tool to run other scripts with
    await flipFuses(path.join(folder, 'Kate.exe'), {
        version: FuseVersion.V1, [FuseV1Options.RunAsNode]: false, [FuseV1Options.EnableNodeOptionsEnvironmentVariable]: false,
        [FuseV1Options.EnableNodeCliInspectArguments]: false, [FuseV1Options.OnlyLoadAppFromAsar]: true,
    });
    // of the languages of the window only the ones Kate speaks
    const languages = path.join(folder, 'locales');
    for (const name of await fs.readdir(languages)) {
        if (!/^(nl|en-US|en-GB|de)\.pak$/.test(name)) {
            await fs.rm(path.join(languages, name));
        }
    }
    return folder;
}

async function installer(folder) {
    const name = `Kate-Setup-${about.version}.exe`;
    const file = path.join(MADE, name);
    execFileSync('makensis', ['-V2', `-DVERSION=${about.version}`, `-DFROM=${folder}`, `-DTO=${file}`, `-DICON=${path.join(HERE, 'icon.ico')}`, path.join(HERE, 'installer.nsi')], {stdio: 'inherit'});
    const data = await fs.readFile(file);
    const note = {version: about.version, file: name, size: data.length, sha256: createHash('sha256').update(data).digest('hex')};
    await fs.writeFile(path.join(MADE, 'kate.json'), JSON.stringify(note, null, 1));
    console.log(note);
}

await screens();
if (process.argv[2] !== 'screens') {
    const folder = await program();
    console.log(folder);
    await installer(folder);
}
