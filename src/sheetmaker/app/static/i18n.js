// The two languages of the page. English is written where it is used (app.js, index.html);
// this file holds the German for every sentence. The server tells which language is on
// (one setting for all screens, German unless changed) and translates its own messages.

let lang = 'en';

export const language = () => lang;
export function setLanguage(to) {
  lang = to === 'de' ? 'de' : 'en';
  document.documentElement.lang = lang;
}

// t('Level {level}', { level: 4 }): the sentence in the current language with its values filled in.
export function t(text, values = {}) {
  const said = (lang === 'de' && DE[text]) || text;
  return said.replace(/\{(\w+)\}/g, (whole, name) => (name in values ? values[name] : whole));
}

// The words written in index.html: every piece of text and every label that has a German version.
export function translatePage(root = document.body) {
  if (lang === 'en') return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const node of nodes) {
    if (node.parentElement.closest('script, style')) continue;
    const plain = node.nodeValue.replace(/\s+/g, ' ').trim();
    if (plain && DE[plain]) node.nodeValue = node.nodeValue.replace(/^(\s*)[\s\S]*?(\s*)$/, `$1${DE[plain].replace(/\$/g, '$$$$')}$2`);
  }
  for (const node of root.querySelectorAll('[aria-label], [placeholder], [alt], [title]')) {
    for (const name of ['aria-label', 'placeholder', 'alt', 'title']) {
      const value = node.getAttribute(name);
      if (value && DE[value]) node.setAttribute(name, DE[value]);
    }
  }
}

const DE = {
  // ---- library
  'That did not work.': 'Das hat nicht geklappt.',
  'Your songs, one rung at a time.': 'Deine Stücke, Sprosse für Sprosse.',
  'Add a song': 'Stück hinzufügen',
  'No songs yet. Put a scanned PDF into': 'Noch keine Stücke. Lege ein gescanntes PDF in',
  ', then choose “Add a song”.': 'und wähle dann „Stück hinzufügen“.',
  'Version of {title}': 'Version von {title}',
  'Folder for {title}': 'Ordner für {title}',
  'Folder': 'Ordner',
  'No folder': 'Kein Ordner',
  'Without a folder': 'Ohne Ordner',
  '1 song': '1 Stück',
  '{n} songs': '{n} Stücke',
  'Move': 'Verschieben',
  'Into a folder': 'In einen Ordner',
  'A new folder': 'Neuer Ordner',
  'Create and move': 'Anlegen und verschieben',
  'optional': 'optional',
  'You are on the original': 'Du bist beim Original',
  'You are on level {level} of {top}': 'Du bist auf Stufe {level} von {top}',
  'arranged from the original': 'nach dem Original arrangiert',
  'with the original': 'mit dem Original',
  'not checked yet': 'noch nicht geprüft',
  'The song file has an error': 'Die Datei des Stücks hat einen Fehler',
  '{n} bars': '{n} Takte',
  'No levels built yet': 'Noch keine Stufen gebaut',
  'Simple': 'Einfach',
  'Arranged from the original': 'Nach dem Original arrangiert',
  'Language': 'Sprache',
  // ---- jobs
  '{done} of {total}': '{done} von {total}',
  'working': 'läuft',
  'finished': 'fertig',
  'stopped': 'abgebrochen',
  // ---- add a song
  'Back to your songs': 'Zurück zu deinen Stücken',
  '‹ Songs': '‹ Stücke',
  'Add a song from a scan': 'Stück aus einem Scan hinzufügen',
  'Click the first page of the song, then its last page.': 'Klicke die erste Seite des Stücks an, dann die letzte.',
  'There are no scans yet. Put a PDF into the folder 1_Sources/ComplexSheetMusic and open this page again.':
    'Es gibt noch keine Scans. Lege ein PDF in den Ordner 1_Sources/ComplexSheetMusic und öffne diese Seite noch einmal.',
  '{name} ({n} pages)': '{name} ({n} Seiten)',
  'Look closer': 'Genauer ansehen',
  'Look closer at page {page}': 'Seite {page} genauer ansehen',
  'Page {page}': 'Seite {page}',
  'No pages chosen yet.': 'Noch keine Seiten gewählt.',
  'Page {page}. Click the last page of the song, or go on if it is a single page.':
    'Seite {page}. Klicke die letzte Seite des Stücks an oder mach weiter, wenn es nur eine Seite ist.',
  'Pages {first} to {last}': 'Seiten {first} bis {last}',
  'Title': 'Titel',
  'Composer': 'Komponist',
  'quarter notes per minute, optional': 'Viertel pro Minute, freiwillig',
  'What to make of it': 'Was daraus werden soll',
  'The tune with an accompaniment built from the chords. Quick, and good for songs.':
    'Die Melodie mit einer Begleitung, die aus den Akkorden gebaut wird. Schnell, und gut für Lieder.',
  'The whole piano part is copied; the levels thin it out, and level 20 is the original.':
    'Der ganze Klaviersatz wird abgeschrieben; die Stufen dünnen ihn aus, und Stufe 20 ist das Original.',
  'Both': 'Beide',
  'You switch between them on the song.': 'Du schaltest am Stück zwischen ihnen um.',
  'Create all levels': 'Alle Stufen erstellen',
  'The scan reader takes about 15 seconds per page, then the levels are built. The result is a machine reading: have it checked before you rely on it. A copy of the whole piano part needs that check more than the tune alone.':
    'Der Scan-Leser braucht etwa 15 Sekunden pro Seite, danach werden die Stufen gebaut. Das Ergebnis ist maschinell gelesen: Lass es prüfen, bevor du dich darauf verlässt. Eine Abschrift des ganzen Klaviersatzes braucht diese Prüfung mehr als die Melodie allein.',
  'Open the song': 'Stück öffnen',
  'Scan page': 'Scan-Seite',
  // ---- one song
  'Loading': 'Lädt',
  'Show the whole text': 'Ganzer Text',
  'Hide the whole text': 'Ganzen Text schließen',
  'Show words in the sheet': 'Text einblenden',
  'Hide words in the sheet': 'Text ausblenden',
  'Song text': 'Liedtext',
  'This song has no levels yet. They are built on the computer that runs Tastenleiter.':
    'Dieses Stück hat noch keine Stufen. Sie werden auf dem Computer gebaut, auf dem Tastenleiter läuft.',
  'This song has no levels yet. Creating them all takes a minute or two.':
    'Dieses Stück hat noch keine Stufen. Alle zu erstellen dauert ein, zwei Minuten.',
  'Hide': 'Ausblenden',
  'Claude Code has checked this song against the scan. Its report:': 'Claude Code hat dieses Stück mit dem Scan verglichen. Sein Bericht:',
  ' The reader was unsure about {n} bars.': ' Bei {n} Takten war sich der Leser unsicher.',
  'This song was read from the scan by machine and has not been checked.{flagged} Expect wrong notes and filler from the accompaniment.':
    'Dieses Stück wurde maschinell aus dem Scan gelesen und ist nicht geprüft.{flagged} Rechne mit falschen Tönen und Fülltönen aus der Begleitung.',
  'Anything you noticed? For example: “bar 12 sounds wrong”, “the intro is missing”. Optional.':
    'Ist dir etwas aufgefallen? Zum Beispiel: „Takt 12 klingt falsch“, „das Vorspiel fehlt“. Freiwillig.',
  'Check with Claude Code': 'Mit Claude Code prüfen',
  'To have it checked on this computer, install Claude Code first (claude.com/claude-code).':
    'Um es auf diesem Computer prüfen zu lassen, installiere zuerst Claude Code (claude.com/claude-code).',
  'The last check ended without marking the song as checked. Its report:':
    'Die letzte Prüfung endete, ohne das Stück als geprüft zu markieren. Ihr Bericht:',
  'The original': 'Das Original',
  'the original': 'das Original',
  'Level {level}': 'Stufe {level}',
  'level {level}': 'Stufe {level}',
  'Level': 'Stufe',
  'Original': 'Original',
  ', your level': ', deine Stufe',
  'Version of this song': 'Version dieses Stücks',
  'Level {level} is {what}': 'Stufe {level} ist {what}',
  'Level 1: {what}': 'Stufe 1: {what}',
  'Level {level} adds: {what}': 'Stufe {level} bringt dazu: {what}',
  ' (changes nothing in this song)': ' (ändert in diesem Stück nichts)',
  'Make {level} my level': '{level} zu meiner Stufe machen',
  'Your level is {level}.': 'Deine Stufe ist {level}.',
  'This is your level.': 'Das ist deine Stufe.',
  '{level} is now your level for this song.': '{level} ist jetzt deine Stufe für dieses Stück.',
  'This level could not be loaded. Build it again on the Mac.': 'Diese Stufe ließ sich nicht laden. Baue sie am Mac noch einmal.',
  'Level {level}, arranged from the original': 'Stufe {level}, nach dem Original arrangiert',
  'quarter note = {bpm}': 'Viertel = {bpm}',
  'Sheet music': 'Noten',
  'This level': 'Diese Stufe',
  'Explain this level': 'Diese Stufe erklären',
  'Hide the explanation': 'Erklärung ausblenden',
  // ---- listening to the recording
  'Position in the recording': 'Position in der Aufnahme',
  'Back to the start': 'Zurück zum Anfang',
  'Play the recording': 'Aufnahme abspielen',
  'Pause': 'Pause',
  'Speed': 'Tempo',
  'Playback speed': 'Abspieltempo',
  'Hands': 'Hände',
  'Left': 'Links',
  'Right': 'Rechts',
  'Repeat bars': 'Takte wiederholen',
  'From bar': 'Von Takt',
  'To bar': 'Bis Takt',
  'from': 'von',
  'to': 'bis',
  'Clear': 'Löschen',
  'Bar {bar}': 'Takt {bar}',
  'Bar {bar} went wrong {n} times in your last runs': 'Takt {bar} ging in deinen letzten Durchgängen {n}-mal schief',
  'The recording for this level is missing. Build the level again on the Mac.': 'Die Aufnahme dieser Stufe fehlt. Baue die Stufe am Mac noch einmal.',
  'Practice log': 'Verlauf',
  'Start play mode': 'Spielmodus starten',
  // ---- sight reading
  'Sight reading': 'Blattspiel',
  'Mouth only': 'Nur Mund',
  'Nobody listens. The line you play is marked, and opening your mouth moves on to the next one. After the last line it starts over.': 'Niemand hört zu. Markiert ist die Zeile, die du spielst, und wenn du den Mund öffnest, geht es zur nächsten. Nach der letzten Zeile beginnt es von vorn.',
  'Line {n} of {all}': 'Zeile {n} von {all}',
  'Open your mouth: next line': 'Mund auf: nächste Zeile',
  'The Mac watches for your mouth': 'Der Mac achtet auf deinen Mund',
  'Chords': 'Akkorde',
  'Words and chords': 'Text und Akkorde',
  'The chords of this song': 'Die Akkorde dieses Stücks',
  'The camera is not available in this browser.': 'In diesem Browser gibt es keine Kamera.',
  'By mouth': 'Per Mund',
  'Next line by mouth': 'Nächste Zeile per Mund',
  'Open your mouth wide for a moment and the sheet moves on by one line. Close it again before the next one. While this is on, the sheet no longer follows the microphone.': 'Mund kurz weit öffnen, und das Blatt rückt eine Notenzeile weiter. Vor dem nächsten Mal wieder schließen. Solange das an ist, folgt das Blatt nicht mehr dem Mikrofon.',
  'Watch my mouth with the camera': 'Meinen Mund mit der Kamera beobachten',
  'How wide to open': 'Wie weit öffnen',
  'Camera to use': 'Kamera',
  'The pictures stay on this Mac: they are measured and forgotten at once. Page Down and Page Up move one line too, for example to go back. When you sing along, leave this off.': 'Die Bilder bleiben auf diesem Mac: Sie werden gemessen und sofort vergessen. Auch die Tasten Bild ab und Bild auf rücken eine Zeile weiter oder zurück. Beim Mitsingen besser ausschalten.',
  'On': 'An',
  'a little': 'ein wenig',
  'clearly': 'deutlich',
  'wide': 'weit',
  'I cannot see your face.': 'Ich sehe dein Gesicht nicht.',
  'Open: next line': 'Offen: nächste Zeile',
  'Closed': 'Geschlossen',
  'Starting the camera. The first time this takes half a minute.': 'Die Kamera startet. Beim ersten Mal dauert das eine halbe Minute.',
  'The camera is blocked for this page. Allow it in the browser’s address bar.': 'Die Kamera ist für diese Seite gesperrt. Erlaube sie in der Adresszeile des Browsers.',
  'Off': 'Aus',
  'a quarter of a beat': 'einen Viertelschlag',
  'half a beat': 'einen halben Schlag',
  '1 beat': '1 Schlag',
  '{n} beats': '{n} Schläge',
  'on the beat': 'auf dem Schlag',
  '{beats} early': '{beats} früher',
  '{beats} late': '{beats} später',
  'Cover at {pace}%, {lead}': 'Abdeckung bei {pace}%, {lead}',
  'Cover {bpm}, {lead}': 'Abdeckung {bpm}, {lead}',
  'Cover {bpm}': 'Abdeckung {bpm}',
  '{pace}% of the written tempo': '{pace}% des notierten Tempos',
  ', {bpm} quarter notes a minute': ', {bpm} Viertel pro Minute',
  'exactly when it is due': 'genau dann, wenn er dran ist',
  '{beats} before it is due': '{beats}, bevor er dran ist',
  '{beats} after it is due': '{beats}, nachdem er dran war',
  'Like a sheet of paper that a teacher moves across the music at a steady tempo. After your first note in play mode, the notes blur and crumble away in time, whether you keep up or not. Your eyes learn to stay ahead of your hands.':
    'Wie ein Blatt Papier, das eine Lehrerin in gleichmäßigem Tempo über die Noten schiebt. Nach deinem ersten Ton im Spielmodus verschwimmen die Noten und zerfallen im Takt, ob du mitkommst oder nicht. Deine Augen lernen, den Händen voraus zu sein.',
  'Cover the notes in play mode': 'Noten im Spielmodus abdecken',
  'Tempo of the cover': 'Tempo der Abdeckung',
  'A note disappears': 'Ein Ton verschwindet',
  'Further ahead is harder: you have to read and remember more before you play it. Start on the beat, then move the cover ahead a little at a time.':
    'Weiter voraus ist schwerer: Du musst mehr lesen und behalten, bevor du es spielst. Beginne auf dem Schlag und schiebe die Abdeckung dann Stück für Stück nach vorn.',
  'Sight reading: the notes were covered at {pace}% of the written tempo, {lead}.':
    'Blattspiel: Die Noten wurden bei {pace}% des notierten Tempos abgedeckt, {lead}.',
  // ---- ears
  'How should I listen?': 'Wie soll ich zuhören?',
  'USB piano': 'USB-Klavier',
  'USB piano: {name}': 'USB-Klavier: {name}',
  'Looking for a piano. If the browser asks whether this page may use MIDI devices, allow it.':
    'Suche ein Klavier. Falls der Browser fragt, ob diese Seite MIDI-Geräte nutzen darf: erlauben.',
  'Exact: every key of both hands is checked.': 'Genau: Jede Taste beider Hände wird geprüft.',
  'No piano found. Connect the Clavinova with a USB cable (the socket marked USB TO HOST), switch it on, then open this again.':
    'Kein Klavier gefunden. Verbinde das Clavinova per USB-Kabel (Buchse USB TO HOST), schalte es ein und öffne das hier noch einmal.',
  'No USB piano found.': 'Kein USB-Klavier gefunden.',
  'Microphone': 'Mikrofon',
  'microphone': 'Mikrofon',
  'the microphone': 'das Mikrofon',
  'Works without a cable. Follows the tune well, hears chords and the left hand less reliably, and only marks wrong notes it is sure about.':
    'Geht ohne Kabel. Folgt der Melodie gut, hört Akkorde und die linke Hand weniger zuverlässig und markiert nur falsche Töne, bei denen es sicher ist.',
  'Demo player': 'Demo-Spieler',
  'demo': 'Demo',
  'The app plays by itself at 80 % with a few slips, to show how play mode looks.':
    'Die App spielt von selbst bei 80 % mit ein paar Patzern, um zu zeigen, wie der Spielmodus aussieht.',
  'Microphone to use': 'Mikrofon',
  'Allow the microphone to choose one': 'Mikrofon erlauben, um eines auszuwählen',
  'Whatever the browser picks': 'Was der Browser auswählt',
  'Record the microphone during this run. The recording stays on this Mac (': 'Mikrofon in diesem Durchgang aufnehmen. Die Aufnahme bleibt auf diesem Mac (',
  ') and helps to improve the listening.': ') und hilft, das Zuhören zu verbessern.',
  'Cancel': 'Abbrechen',
  'Close': 'Schließen',
  'This browser does not let the page use the microphone here. Let the Mac do the listening.':
    'Dieser Browser lässt die Seite hier nicht ans Mikrofon. Lass den Mac zuhören.',
  'Click once in the window on the Mac, so it may listen.': 'Klicke einmal ins Fenster am Mac, damit er zuhören darf.',
  'The microphone is blocked for this page. Allow it in the browser’s address bar.':
    'Das Mikrofon ist für diese Seite gesperrt. Erlaube es in der Adresszeile des Browsers.',
  'The microphone is blocked for this page. Allow it in the browser’s address bar, then start again.':
    'Das Mikrofon ist für diese Seite gesperrt. Erlaube es in der Adresszeile des Browsers und starte dann noch einmal.',
  // ---- play mode
  'Listening': 'Hört zu',
  'Listening to the piano': 'Hört dem Klavier zu',
  'Listening through {mic}': 'Hört zu über {mic}',
  'Both hands': 'Beide Hände',
  'Left hand only': 'Nur linke Hand',
  'Right hand only': 'Nur rechte Hand',
  'Left hand': 'Linke Hand',
  'Right hand': 'Rechte Hand',
  'your tempo': 'dein Tempo',
  'Play the first note': 'Spiel den ersten Ton',
  'Played through': 'Durchgespielt',
  ' at {percent}% of the written tempo': ' bei {percent}% des notierten Tempos',
  'Waiting for the right note': 'Wartet auf den richtigen Ton',
  'Steady': 'Gleichmäßig',
  'Getting faster': 'Wird schneller',
  'Slowing down': 'Wird langsamer',
  'right': 'richtig',
  'slips': 'Patzer',
  'slips heard': 'gehörte Patzer',
  'Wait for the right note': 'Auf den richtigen Ton warten',
  'From the top': 'Von vorn',
  'Finish': 'Beenden',
  'Recording saved: {file}': 'Aufnahme gespeichert: {file}',
  'The recording could not be saved. {why}': 'Die Aufnahme ließ sich nicht speichern. {why}',
  'Too short to count as a run.': 'Zu kurz, um als Durchgang zu zählen.',
  // ---- the result of a run
  'That run': 'Dieser Durchgang',
  ', left hand': ', linke Hand',
  ', right hand': ', rechte Hand',
  'Stopped in bar {bar}': 'Aufgehört in Takt {bar}',
  'notes right': 'Töne richtig',
  'your tempo (written: {bpm})': 'dein Tempo (notiert: {bpm})',
  'Even': 'Gleichmäßig',
  'Fairly even': 'Ziemlich gleichmäßig',
  'Uneven': 'Ungleichmäßig',
  'pulse': 'Puls',
  'Through the microphone only clear wrong notes are counted; left-out notes and chords are not judged.':
    'Über das Mikrofon zählen nur eindeutig falsche Töne; ausgelassene Töne und Akkorde werden nicht bewertet.',
  'Repeating bars {from} to {to}. Play the recording or start play mode.':
    'Takte {from} bis {to} werden wiederholt. Spiel die Aufnahme ab oder starte den Spielmodus.',
  'Where it went wrong. Choose a bar to repeat it with its neighbours:':
    'Wo es schiefging. Wähle einen Takt, um ihn mit seinen Nachbarn zu wiederholen:',
  'Go to {level}': 'Weiter: {level}',
  'Two clean, even runs in a row. {level} is waiting.': 'Zwei saubere, gleichmäßige Durchgänge in Folge. {level} wartet.',
  'Each hand has had its turn. Put them together?': 'Jede Hand war dran. Beide zusammen?',
  'That hand sits. Now the right one?': 'Diese Hand sitzt. Jetzt die rechte?',
  'That hand sits. Now the left one?': 'Diese Hand sitzt. Jetzt die linke?',
  // ---- practice log
  'No runs on {level} yet. Start play mode and play it through; every run is kept here.':
    'Noch keine Durchgänge für {level}. Starte den Spielmodus und spiel es durch; jeder Durchgang wird hier festgehalten.',
  'Bars that keep going wrong (marked with a red dot on the sheet). Choose one to repeat it:':
    'Takte, die immer wieder schiefgehen (im Notenblatt mit einem roten Punkt markiert). Wähle einen, um ihn zu wiederholen:',
  'When': 'Wann',
  'Notes right': 'Töne richtig',
  'Tempo': 'Tempo',
  'Pulse': 'Puls',
  'Heard by': 'Gehört über',
  ' (not to the end)': ' (nicht bis zum Ende)',
  'left': 'links',
  'both': 'beide',
  'even': 'gleichmäßig',
  'fairly even': 'ziemlich gleichmäßig',
  'uneven': 'ungleichmäßig',
  // ---- iPad
  'iPad as the sheet': 'iPad als Notenblatt',
  'Put the iPad on the music stand and let this Mac listen. The iPad shows the sheet, follows your playing and can start play mode.':
    'Stell das iPad aufs Notenpult und lass diesen Mac zuhören. Das iPad zeigt die Noten, folgt deinem Spiel und kann den Spielmodus starten.',
  'Share on my home network': 'In meinem Heimnetz freigeben',
  'Anyone on the same Wi-Fi can open these addresses while sharing is on. Adding songs and the Claude Code check stay on this Mac. Keep this window open: this Mac does the listening.':
    'Solange die Freigabe an ist, kann jeder im selben WLAN diese Adressen öffnen. Stücke hinzufügen und die Prüfung mit Claude Code bleiben auf diesem Mac. Lass dieses Fenster offen: Dieser Mac hört zu.',
  'Asked the Mac to listen.': 'Den Mac gebeten zuzuhören.',
  'The Mac says: {error}': 'Der Mac meldet: {error}',
  'The Mac hears the piano': 'Der Mac hört das Klavier',
  'The Mac listens through its microphone': 'Der Mac hört über sein Mikrofon zu',
  'Play mode ended on the Mac.': 'Der Spielmodus wurde am Mac beendet.',
  'QR code with the address for the iPad': 'QR-Code mit der Adresse für das iPad',
  'Point the iPad’s camera at the code and tap the link it shows.': 'Richte die Kamera des iPads auf den Code und tippe auf den Link, den sie zeigt.',
  'Or type one of these into Safari:': 'Oder tippe eine dieser Adressen in Safari ein:',
  'Open one of these in Safari on the iPad:': 'Öffne eine dieser Adressen in Safari auf dem iPad:',
  'Tastenleiter is not running. Start it with “uv run sheet app”.': 'Tastenleiter läuft nicht. Starte es mit „uv run sheet app“.',
};

export const GERMAN = DE;   // for the test that every sentence of the page has its German
