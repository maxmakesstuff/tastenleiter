"""The second language. English is written where it is used; this file holds the German for it.

`tr(text, lang)` gives the German sentence for an English one (or the English one back when there
is none), and `note`, `chord`, `key` name pitches the German way: H for B, B for B flat, Fis, Es.
The app has its own list for what the page itself says (`app/static/i18n.js`).
"""
from __future__ import annotations

import re

LANGS = ("de", "en")
DEFAULT = "de"


def tr(text: str, lang: str) -> str:
    return DE.get(text, text) if lang == "de" else text


def note(name: str, lang: str) -> str:
    """'F#' -> 'Fis', 'Bb' -> 'B', 'B' -> 'H' in German; unchanged in English."""
    if lang != "de":
        return name
    m = re.fullmatch(r"([A-G])([#b]*)", name)
    if not m:
        return name
    letter, marks = m[1], m[2]
    if not marks:
        return "H" if letter == "B" else letter
    if marks[0] == "#":
        return ("H" if letter == "B" else letter) + "is" * len(marks)
    if letter == "B":
        return "B" if len(marks) == 1 else "Heses"
    return letter + ("s" if letter in "AE" else "es") + "es" * (len(marks) - 1)


def chord(name: str, lang: str) -> str:
    """A chord symbol with German roots: 'F#m7/C#' -> 'Fism7/Cis', 'Bb' -> 'B', 'B7' -> 'H7'."""
    if lang != "de" or not name:
        return name
    def one(part: str) -> str:
        m = re.match(r"[A-G][#b]*", part)
        return note(m[0], lang) + part[m.end():] if m else part
    return "/".join(one(part) for part in name.split("/"))


def key(name: str, lang: str) -> str:
    """'F#m' -> 'fis-Moll', 'Bb' -> 'B-Dur' in German; unchanged in English."""
    if lang != "de":
        return name
    m = re.fullmatch(r"([A-G][#b]*)(m?)", name)
    if not m:
        return name
    return f"{note(m[1], lang).lower()}-Moll" if m[2] else f"{note(m[1], lang)}-Dur"


def page_words(level: int | None, version: str, lang: str) -> str:
    """The line under the title of a printed level."""
    if level is None:
        return tr("Original", lang)
    text = tr("Level {n}, arranged from the original" if version == "arranged" else "Level {n}", lang)
    return text.format(n=level)


DE = {
    # ---- the ladder (ladder.py)
    "rhythm": "Rhythmus", "key": "Tonart", "lh": "linke Hand", "rh": "rechte Hand",
    "quarter notes and longer only": "nur Viertelnoten und längere",
    "eighth notes in pairs on the beat": "Achtelnoten paarweise auf dem Schlag",
    "dotted quarter + eighth": "punktierte Viertel + Achtel",
    "syncopation and ties across beats (eighth-note level)": "Synkopen und Haltebögen über den Schlag (in Achteln)",
    "sixteenth notes, straight": "Sechzehntelnoten, gerade",
    "original melody rhythm": "der Rhythmus der Melodie wie im Original",
    "no key signature (C major / A minor)": "keine Vorzeichen (C-Dur / a-Moll)",
    "up to 1 sharp or flat": "bis zu 1 Kreuz oder b",
    "up to 2 sharps or flats": "bis zu 2 Kreuze oder b",
    "up to 3 sharps or flats": "bis zu 3 Kreuze oder b",
    "original key, modulations kept": "Originaltonart, mit ihren Tonartwechseln",
    "one held bass note per bar": "ein gehaltener Basston pro Takt",
    "held bass notes, up to two per bar": "gehaltene Basstöne, bis zu zwei pro Takt",
    "bass note on every chord change": "ein Basston bei jedem Akkordwechsel",
    "open fifths (two notes) on every chord change": "leere Quinten (zwei Töne) bei jedem Akkordwechsel",
    "root and fifth alternating": "Grundton und Quinte im Wechsel",
    "broken chords in quarter notes": "gebrochene Akkorde in Vierteln",
    "broken chords in eighth notes (1-5-8-5)": "gebrochene Akkorde in Achteln (1-5-8-5)",
    "flowing eighth-note arpeggios up to the tenth": "fließende Achtel-Arpeggien bis zur Dezime",
    "the original's bass with one more of its notes, held": "der Bass des Originals mit einem weiteren seiner Töne, gehalten",
    "the original's bass, then its chord": "der Bass des Originals, danach sein Akkord",
    "the original left hand, only what falls on the beats": "die linke Hand des Originals, nur was auf die Schläge fällt",
    "the original left hand on beats and half beats": "die linke Hand des Originals auf Schlägen und halben Schlägen",
    "the original left hand, every note": "die linke Hand des Originals, jeder Ton",
    "single-line melody": "einstimmige Melodie",
    "one harmony note under the melody on chord changes": "ein Akkordton unter der Melodie bei Akkordwechseln",
    "two harmony notes on chord changes and downbeats": "zwei Akkordtöne bei Akkordwechseln und auf der Eins",
    "one of the original's notes under the melody on main beats": "ein Ton des Originals unter der Melodie auf den Hauptschlägen",
    "the original's notes under the melody": "die Töne des Originals unter der Melodie",
    "the original: the piece as written": "das Original: das Stück, wie es geschrieben steht",
    "the piece as written: both hands complete": "das Stück wie geschrieben: beide Hände vollständig",

    # ---- the printed page
    "Level {n}": "Stufe {n}",
    "Level {n}, arranged from the original": "Stufe {n}, nach dem Original arrangiert",
    "Original": "Original",
    "Words and chords": "Text und Akkorde",

    # ---- explanations (explain.py): the left hand, simple ladder
    "The left hand plays one note per bar and holds it: the bass note of the chord the bar starts with. "
    "That note is the foundation of the harmony. Everything the left hand does further up the ladder grows out of it.":
        "Die linke Hand spielt einen Ton pro Takt und hält ihn: den Basston des Akkords, mit dem der Takt beginnt. "
        "Dieser Ton ist das Fundament der Harmonie. Alles, was die linke Hand weiter oben auf der Leiter tut, wächst aus ihm heraus.",
    "Still held bass notes, but now two in a bar where the harmony changes in the middle of it: the bass moves "
    "when the chord does.":
        "Weiterhin gehaltene Basstöne, aber jetzt zwei in einem Takt, wenn die Harmonie in der Taktmitte wechselt: "
        "Der Bass bewegt sich, wenn der Akkord es tut.",
    "The bass now follows every chord change. This is the complete bass line of the piece, one note per chord.":
        "Der Bass folgt jetzt jedem Akkordwechsel. Das ist die vollständige Basslinie des Stücks, ein Ton pro Akkord.",
    "Every bass note gets its fifth on top, two notes struck together. Root and fifth are the frame of a chord; "
    "the note that makes it major or minor is left to the tune.":
        "Jeder Basston bekommt seine Quinte dazu, zwei Töne gleichzeitig angeschlagen. Grundton und Quinte sind der Rahmen "
        "eines Akkords; der Ton, der ihn zu Dur oder Moll macht, bleibt der Melodie überlassen.",
    "Root and fifth are no longer struck together but one after the other. The same two notes as one level "
    "below, spread over the bar: the first step from a held chord to an accompaniment that moves.":
        "Grundton und Quinte werden nicht mehr zusammen angeschlagen, sondern nacheinander. Dieselben zwei Töne wie eine "
        "Stufe tiefer, über den Takt verteilt: der erste Schritt vom gehaltenen Akkord zu einer Begleitung, die sich bewegt.",
    "The chord is broken up into single notes, one per beat: root, third, fifth. All three notes of the chord "
    "are there now, so the left hand alone tells you whether it is major or minor.":
        "Der Akkord wird in einzelne Töne zerlegt, einer pro Schlag: Grundton, Terz, Quinte. Jetzt sind alle drei Töne des "
        "Akkords da, die linke Hand allein verrät also, ob es Dur oder Moll ist.",
    "The same broken chords in eighth notes: root, fifth, octave, fifth. Twice as many notes, but the hand "
    "still only spells out the chord of the bar.":
        "Dieselben gebrochenen Akkorde in Achteln: Grundton, Quinte, Oktave, Quinte. Doppelt so viele Töne, aber die Hand "
        "buchstabiert immer noch nur den Akkord des Takts.",
    "Flowing arpeggios that reach a tenth above the bass. It fills the space between bass and tune, but it is "
    "still one chord per group. The first note of each group is the note you played alone at level 1.":
        "Fließende Arpeggien, die bis zur Dezime über dem Bass reichen. Das füllt den Raum zwischen Bass und Melodie, "
        "aber es ist immer noch ein Akkord pro Gruppe. Der erste Ton jeder Gruppe ist der Ton, den du auf Stufe 1 allein gespielt hast.",
    # arranged ladder
    "From here on the left hand is the composer's own. Per chord it plays the bass note of the original together "
    "with the note the original most often puts above it, and holds both.":
        "Ab hier ist die linke Hand die des Komponisten. Pro Akkord spielt sie den Basston des Originals zusammen mit dem "
        "Ton, den das Original am häufigsten darüber setzt, und hält beide.",
    "The original's bass note first, then the rest of its chord as a block. That is the skeleton of the "
    "accompaniment as the composer wrote it: bass, then harmony.":
        "Zuerst der Basston des Originals, dann der Rest seines Akkords als Block. Das ist das Gerüst der Begleitung, "
        "wie der Komponist sie geschrieben hat: Bass, dann Harmonie.",
    "The composer's left hand, but only the notes that fall on a beat. What it plays between the beats is "
    "still left out, so the shape is there and the hand has time.":
        "Die linke Hand des Komponisten, aber nur die Töne, die auf einen Schlag fallen. Was sie zwischen den Schlägen "
        "spielt, fehlt noch: Die Form ist da, und die Hand hat Zeit.",
    "The composer's left hand on the beats and half way between them. Only the fastest notes are still missing.":
        "Die linke Hand des Komponisten auf den Schlägen und in der Mitte dazwischen. Nur die schnellsten Töne fehlen noch.",
    "The composer's left hand, every note, written as one line. What is still missing is in the original "
    "(level 20): notes held under moving ones, ornaments, second voices.":
        "Die linke Hand des Komponisten, jeder Ton, als eine Linie geschrieben. Was noch fehlt, steht im Original "
        "(Stufe 20): gehaltene Töne unter bewegten, Verzierungen, zweite Stimmen.",
    # rhythm
    "The tune moves in quarter notes and longer, so the eyes can stay ahead of the hands.":
        "Die Melodie bewegt sich in Vierteln und längeren Noten, damit die Augen den Händen voraus bleiben können.",
    "Eighth notes come in, always in pairs on the beat, so every beat still starts with a note.":
        "Achtelnoten kommen dazu, immer paarweise auf dem Schlag: Jeder Schlag beginnt weiterhin mit einem Ton.",
    "The dotted quarter with an eighth appears: the first rhythm where a note starts between two beats.":
        "Die punktierte Viertel mit Achtel taucht auf: der erste Rhythmus, bei dem ein Ton zwischen zwei Schlägen beginnt.",
    "Syncopation: notes that start off the beat and are held across it. The pulse has to be felt, not read.":
        "Synkopen: Töne, die neben dem Schlag beginnen und über ihn hinweg gehalten werden. Den Puls muss man fühlen, nicht lesen.",
    "Sixteenth notes, still straight on the grid.": "Sechzehntelnoten, weiterhin gerade im Raster.",
    "The tune has its original rhythm.": "Die Melodie hat ihren Originalrhythmus.",
    # key
    "The piece is moved into a key without sharps or flats, so only white keys are needed apart from single marked notes.":
        "Das Stück ist in eine Tonart ohne Vorzeichen versetzt: Bis auf einzelne markierte Töne braucht es nur weiße Tasten.",
    "The key may have one sharp or flat.": "Die Tonart darf ein Kreuz oder b haben.",
    "The key may have two sharps or flats.": "Die Tonart darf zwei Kreuze oder b haben.",
    "The key may have three sharps or flats.": "Die Tonart darf drei Kreuze oder b haben.",
    "The piece is in its original key, and it changes key where the composer does.":
        "Das Stück steht in seiner Originaltonart und wechselt die Tonart dort, wo der Komponist es tut.",
    # right hand
    "The right hand plays the tune alone.": "Die rechte Hand spielt die Melodie allein.",
    "Where the chord changes, the right hand adds one note of that chord under the tune.":
        "Wo der Akkord wechselt, legt die rechte Hand einen Ton dieses Akkords unter die Melodie.",
    "On chord changes and at the start of a bar the right hand adds two chord notes under the tune.":
        "Bei Akkordwechseln und am Taktanfang legt die rechte Hand zwei Akkordtöne unter die Melodie.",
    "On the main beats the right hand adds the note the composer wrote directly under the tune.":
        "Auf den Hauptschlägen ergänzt die rechte Hand den Ton, den der Komponist direkt unter die Melodie geschrieben hat.",
    "The right hand plays the tune with all the notes the composer wrote under it at the same moment.":
        "Die rechte Hand spielt die Melodie mit allen Tönen, die der Komponist im selben Moment darunter geschrieben hat.",
    # harmony
    " and more": " und weitere",
    "The piece is built on {n} chords: {names}": "Das Stück ist aus {n} Akkorden gebaut: {names}",
    "The piece is built on {n} chord: {names}": "Das Stück ist aus {n} Akkord gebaut: {names}",
    " and others. ": " und weiteren. ",
    "{home} is home: {n} of {total} bars start on it. ": "{home} ist das Zuhause: {n} von {total} Takten beginnen damit. ",
    "A name like {turned} means the chord of {chord} with {bass} as its lowest note: "
    "the harmony is {chord}, the left hand plays {bass}. ":
        "Ein Name wie {turned} bedeutet den Akkord {chord} mit {bass} als tiefstem Ton: "
        "Die Harmonie ist {chord}, die linke Hand spielt {bass}. ",
    "The chords of bars {a}-{b} come back in bars {spots}: learn them once and you know those bars too. ":
        "Die Akkorde der Takte {a}-{b} kehren in den Takten {spots} wieder: Einmal gelernt, kennst du auch diese Takte. ",
    "The original is in {old}; this level is moved to {new}. Every chord moved by the same "
    "distance, so they relate to each other exactly as in the original.":
        "Das Original steht in {old}; diese Stufe ist nach {new} versetzt. Jeder Akkord wurde um denselben Abstand "
        "verschoben, sie stehen also genau so zueinander wie im Original.",
    # patterns
    "{n} of {total} bars use one and the same left-hand shape (same rhythm, same distances "
    "between the notes), only moved to the chord of the bar: bars {bars}.":
        "{n} von {total} Takten nutzen ein und dieselbe Figur der linken Hand (gleicher Rhythmus, gleiche Abstände "
        "zwischen den Tönen), nur auf den Akkord des Takts verschoben: Takte {bars}.",
    "Bars {bars} are note for note the same in the left hand.": "Die Takte {bars} sind in der linken Hand Ton für Ton gleich.",
    " The same bass note keeps coming back: that is the home of the piece.":
        " Derselbe Basston kehrt immer wieder: Das ist das Zuhause des Stücks.",
    "The left hand has no bar pattern that keeps coming back here; it follows the harmony bar by bar.":
        "Die linke Hand hat hier kein Taktmuster, das immer wiederkehrt; sie folgt der Harmonie Takt für Takt.",
    "bar {n} ({chord}): {played}": "Takt {n} ({chord}): {played}",
    # texture of the original
    "one note or chord held through the bar": "einen Ton oder Akkord, der den Takt über gehalten wird",
    "a bass note followed by chords": "einen Basston, gefolgt von Akkorden",
    "broken chords, the notes of the harmony one after the other": "gebrochene Akkorde, die Töne der Harmonie nacheinander",
    "a line of single notes that walks with the harmony": "eine Linie aus Einzeltönen, die mit der Harmonie mitgeht",
    "chords and single notes mixed": "Akkorde und Einzeltöne gemischt",
    "Most of the time ({n} of {total} bars) the composer's left hand plays {what}":
        "Meistens ({n} von {total} Takten) spielt die linke Hand des Komponisten {what}",
    "; in {n} bars it is {what}": "; in {n} Takten spielt sie {what}",
    # headings and the rest
    "The harmony": "Die Harmonie",
    "What the left hand does": "Was die linke Hand macht",
    " The first bars: {sample}.": " Die ersten Takte: {sample}.",
    "Where it repeats": "Wo es sich wiederholt",
    "The right hand": "Die rechte Hand",
    "the rhythm of the tune": "der Rhythmus der Melodie", "the key": "die Tonart",
    "the left hand": "die linke Hand", "the right hand": "die rechte Hand",
    "New since level {n}": "Neu seit Stufe {n}",
    "Only {what} changed: {label}. ": "Geändert hat sich nur {what}: {label}. ",
    "Simple and arranged": "Einfach und arrangiert",
    "Up to level 6 both versions have the same left hand: bass notes only. From level 7 the arranged "
    "version takes its left hand from the composer, the simple one builds a pattern from the chords.":
        "Bis Stufe 6 haben beide Versionen dieselbe linke Hand: nur Basstöne. Ab Stufe 7 nimmt die arrangierte Version "
        "ihre linke Hand vom Komponisten, die einfache baut ein Muster aus den Akkorden.",
    "What stays the same": "Was gleich bleibt",
    "The chords and their bass notes are the same on every level of this piece. A higher level does not "
    "bring new harmony, it shows more of the same one. If you can name the chord of a bar here, you can "
    "name it in the original.":
        "Die Akkorde und ihre Basstöne sind auf jeder Stufe dieses Stücks dieselben. Eine höhere Stufe bringt keine neue "
        "Harmonie, sie zeigt mehr von derselben. Wenn du hier den Akkord eines Takts benennen kannst, kannst du es auch im Original.",
    " In places it is written in two voices: one note is held while another moves above or below it. "
    "Stems up and stems down tell them apart.":
        " Stellenweise ist sie zweistimmig geschrieben: Ein Ton wird gehalten, während sich ein anderer darüber oder "
        "darunter bewegt. Hälse nach oben und Hälse nach unten unterscheiden die Stimmen.",
    "The piece as written": "Das Stück, wie es geschrieben steht",
    "This is the composer's text, not an arrangement: both hands complete, with second voices, ornaments "
    "and grace notes. Compare a bar with the same bar at level 19, 15 or 7: the bass note and the chord "
    "are the ones you already know. The levels below showed parts of this accompaniment; here it is whole.":
        "Das ist der Notentext des Komponisten, kein Arrangement: beide Hände vollständig, mit zweiten Stimmen, "
        "Verzierungen und Vorschlägen. Vergleiche einen Takt mit demselben Takt auf Stufe 19, 15 oder 7: Basston und "
        "Akkord sind die, die du schon kennst. Die Stufen darunter zeigten Teile dieser Begleitung; hier ist sie ganz.",

    # ---- what the app's server says (app/server.py)
    "Stopped: {error}": "Abgebrochen: {error}",
    "Level {level} ready": "Stufe {level} fertig",
    "Level {level} failed: {why}": "Stufe {level} fehlgeschlagen: {why}",
    "The original is ready": "Das Original ist fertig",
    "The song needs a title.": "Das Stück braucht einen Titel.",
    "Unknown choice of versions.": "Unbekannte Auswahl der Versionen.",
    "There is already a song called '{title}'. Give this one another title or remove its files in songs/.":
        "Es gibt schon ein Stück namens „{title}“. Gib diesem einen anderen Titel oder entferne dessen Dateien in songs/.",
    "Reading pages {first} to {last} of {name}. This takes about 15 seconds per page.":
        "Lese die Seiten {first} bis {last} von {name}. Das dauert etwa 15 Sekunden pro Seite.",
    "The scan reader could not turn these pages into a song. The log above says where it stopped.":
        "Der Scan-Leser konnte aus diesen Seiten kein Stück machen. Im Protokoll oben steht, wo er aufgehört hat.",
    "Building all levels.": "Baue alle Stufen.",
    "Done. The song is a machine reading and has not been checked against the scan yet.":
        "Fertig. Das Stück ist maschinell gelesen und noch nicht mit dem Scan verglichen.",
    "Claude Code is not installed on this computer.": "Claude Code ist auf diesem Computer nicht installiert.",
    "Claude Code is checking the song against the scan. This can take a while.":
        "Claude Code vergleicht das Stück mit dem Scan. Das kann eine Weile dauern.",
    "Claude Code stopped with an error. The log above has the details.":
        "Claude Code hat mit einem Fehler aufgehört. Die Einzelheiten stehen im Protokoll oben.",
    "This computer is not connected to a network.": "Dieser Computer ist mit keinem Netzwerk verbunden.",
    "Not found": "Nicht gefunden",
    "Adding songs works on the Mac itself.": "Stücke hinzufügen geht nur am Mac selbst.",
    "No such page": "Diese Seite gibt es nicht",
    "No such job": "Diesen Auftrag gibt es nicht",
    "No such song": "Dieses Stück gibt es nicht",
    "Turning lines with the mouth needs a Mac with Apple's command line tools (xcode-select --install).":
        "Umblättern per Mund braucht einen Mac mit Apples Kommandozeilen-Werkzeugen (xcode-select --install).",
    "Not a picture.": "Das ist kein Bild.",
    "This works on the Mac itself, not from a shared screen.": "Das geht nur am Mac selbst, nicht von einem geteilten Bildschirm.",
    "Not a recording.": "Das ist keine Aufnahme.",
    "Unknown song or level": "Unbekanntes Stück oder unbekannte Stufe",
    "This song has no such version": "Diese Version hat das Stück nicht",
    "Unknown language": "Unbekannte Sprache",
    "Unknown scan": "Unbekannter Scan",
    "Unknown song": "Unbekanntes Stück",
    "Adding {title}": "{title} wird hinzugefügt",
    "Building all levels of {title}": "Alle Stufen von {title} werden gebaut",
    "Claude Code checks {title}": "Claude Code prüft {title}",
    "Claude Code is not installed on this computer. Install it from claude.com/claude-code, then try again.":
        "Claude Code ist auf diesem Computer nicht installiert. Installiere es von claude.com/claude-code und versuche es dann noch einmal.",
}
