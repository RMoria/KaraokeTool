// A clock that goes on when the window is put away (a page's own is slowed
// down then).
setInterval(() => postMessage(0), 250);
