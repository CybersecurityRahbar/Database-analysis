import { mkdir, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
const resources=resolve(process.cwd(),"android/app/src/main/res");
const vector=[
'<?xml version="1.0" encoding="utf-8"?>',
'<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">',
'<path android:fillColor="#07152B" android:pathData="M0,0h108v108h-108z"/>',
'<path android:fillColor="#0B2F58" android:pathData="M16,25 C16,16 33,10 54,10 C75,10 92,16 92,25 L92,72 C92,82 75,88 54,88 C33,88 16,82 16,72 Z"/>',
'<path android:fillColor="#0D5A91" android:pathData="M16,25 C16,16 33,10 54,10 C75,10 92,16 92,25 C92,34 75,40 54,40 C33,40 16,34 16,25 Z"/>',
'<path android:fillColor="#25D9F4" android:pathData="M17,44 C17,53 34,59 54,59 C74,59 91,53 91,44 L91,50 C91,59 74,65 54,65 C34,65 17,59 17,50 Z"/>',
'<path android:fillColor="#1DA8E8" android:pathData="M17,67 C17,76 34,82 54,82 C74,82 91,76 91,67 L91,73 C91,82 74,88 54,88 C34,88 17,82 17,73 Z"/>',
'<path android:fillColor="#0A2445" android:pathData="M54,39 C36,39 22,44 22,51 C22,58 36,63 54,63 C72,63 86,58 86,51 C86,44 72,39 54,39 Z"/>',
'<path android:fillColor="#0E6BA5" android:pathData="M54,44 C40,44 29,47 29,52 C29,57 40,60 54,60 C68,60 79,57 79,52 C79,47 68,44 54,44 Z"/>',
'<path android:fillColor="#63F0FF" android:pathData="M40,49h7v3h-7z M40,54h11v3h-11z"/>',
'<path android:fillColor="#45D8FF" android:pathData="M62,53h4v7h-4z M69,49h4v11h-4z M76,45h4v15h-4z"/>',
'<path android:fillColor="#BDF8FF" android:pathData="M75,67 C75,58 82,51 91,51 C100,51 107,58 107,67 C107,76 100,83 91,83 C82,83 75,76 75,67 Z"/>',
'<path android:fillColor="#10345C" android:pathData="M80,67 C80,61 85,56 91,56 C97,56 102,61 102,67 C102,73 97,78 91,78 C85,78 80,73 80,67 Z"/>',
'<path android:fillColor="#D0FBFF" android:pathData="M97,79l8,8 -5,5 -8,-8z"/>',
'</vector>'
].join("\n");
const adaptive=[
'<?xml version="1.0" encoding="utf-8"?>',
'<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">',
'<background android:drawable="@color/ic_launcher_background"/>',
'<foreground android:drawable="@drawable/ic_launcher_foreground"/>',
'</adaptive-icon>'
].join("\n");
const colors='<?xml version="1.0" encoding="utf-8"?>\n<resources><color name="ic_launcher_background">#07152B</color></resources>';
const legacy=vector.replace('android:width="108dp" android:height="108dp"','android:width="48dp" android:height="48dp"');
const entries=[
 ["drawable/ic_launcher_foreground.xml",vector],
 ["mipmap-anydpi/ic_launcher.xml",legacy],
 ["mipmap-anydpi/ic_launcher_round.xml",legacy],
 ["mipmap-anydpi-v26/ic_launcher.xml",adaptive],
 ["mipmap-anydpi-v26/ic_launcher_round.xml",adaptive],
 ["values/ic_launcher_background.xml",colors]
];
for(const [relative,content] of entries){
 const file=resolve(resources,relative);
 await mkdir(dirname(file),{recursive:true});
 await writeFile(file,content,"utf8");
}
console.log("Applied vector and adaptive launcher icons.");