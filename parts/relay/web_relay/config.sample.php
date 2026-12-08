<?php
// KaraokeTool relay - copy to config.php on the server and fill in.
// The folder where the relay keeps its queue (on the network storage,
// writable for the web user, outside the web folder).
const KT_DATA = '/mnt/kt_nas/kt_relay';
// The SHA-256 of the main computer's key (the program on the laptop and
// the owner's browser). Make a key and its hash with:
//   php -r '$k=bin2hex(random_bytes(24)); echo $k, "\n", hash("sha256",$k), "\n";'
const KT_MAIN_KEY_SHA256 = 'put-the-hash-here';
// v1.0.66: where the store of separations and transcriptions is on the
// network storage (the program's "extra storage"); without this line
// KT_overflow beside KT_DATA is taken.
// const KT_STORE = '/mnt/kt_nas/KT_overflow';
