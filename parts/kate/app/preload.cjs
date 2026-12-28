// Kate: what the screens may ask of the program, and nothing else.
const {contextBridge, ipcRenderer} = require('electron');

const ask = (name) => (...values) => ipcRenderer.invoke(name, ...values);
contextBridge.exposeInMainWorld('program', {
    about: ask('about'), depot: ask('depot'), files: ask('files'), want: ask('want'), retry: ask('retry'), forget: ask('forget'), again: ask('again'),
    clear: ask('clear'), folder: ask('folder'), playing: ask('playing'), full: ask('full'), small: ask('small'), look: ask('look'), renew: ask('renew'),
    onDepot: (hear) => ipcRenderer.on('depot', (_event, state) => hear(state)),
    onRenewing: (hear) => ipcRenderer.on('renewing', (_event, share) => hear(share)),
});
