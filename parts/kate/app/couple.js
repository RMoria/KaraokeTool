// Kate: the line from the customers' page - "https://site/kate/#ABCD-EFGH",
// or only the code when the site is known from before.

export function siteOf(line, before = '') {
    const text = String(line || '').trim();
    const [address, code] = text.includes('#') ? [text.slice(0, text.lastIndexOf('#')), text.slice(text.lastIndexOf('#') + 1)] : ['', text];
    let site = '';
    if (address) {
        try {
            const url = new URL(/^https?:\/\//i.test(address) ? address : `https://${address}`);
            // the key of the player goes to it: never in the open
            if (url.protocol === 'https:' || ['localhost', '127.0.0.1'].includes(url.hostname)) {
                site = `${url.origin}${url.pathname.replace(/index\.php$/, '').replace(/\/*$/, '/')}`;
            }
        } catch { /* no address */ }
    }
    return {site: address ? site : before, code: code.toUpperCase().replace(/[^A-Z0-9]/g, '')};
}
