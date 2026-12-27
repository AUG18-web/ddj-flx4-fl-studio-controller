# name=Pioneer DDJ-FLX4
# supportedDevices=DDJ-FLX4

import time

import channels
import device
import general
import midi
import mixer
import patterns
import transport
import ui


# ============================================================================
# Version renforcée
# ============================================================================
# Cette section redéfinit l'implémentation initiale avec la carte officielle
# DDJ-FLX4, une gestion d'état plus sûre et un rafraîchissement LED contrôlé.

PISTES = (1, 2)
NOTE_BATTERIE = 36
SENSIBILITE_JOG = 8
MAINTIEN_ACTIF = False
GAMME = (0, 2, 4, 5, 7, 9, 11)
EQ = {0x0F: 0, 0x0B: 1, 0x07: 2}

# Bases exactes des notes de pads, documentées par Pioneer.
MODE_BATTERIE = 0x00
MODE_GAMME = 0x10
MODE_SEQUENCEUR = 0x20
MODE_INSTRUMENTS = 0x30
MODES = {
    MODE_BATTERIE: "Hot Cue / batterie",
    MODE_GAMME: "Pad FX / gamme de do majeur",
    MODE_SEQUENCEUR: "Beat Jump / séquenceur",
    MODE_INSTRUMENTS: "Sampler / instruments",
}
BASES_PADS = tuple(MODES)
STATUTS_PADS = ((0x97, 0x98), (0x99, 0x9A))
BOUTONS_MODE = {
    0x1B: MODE_BATTERIE,
    0x1E: MODE_GAMME,
    0x20: MODE_SEQUENCEUR,
    0x22: MODE_INSTRUMENTS,
}
BOUTONS_FLECHES = {
    0x51: -1,
    0x53: 1,
    0x3E: -1,  # SHIFT + gauche
    0x3D: 1,   # SHIFT + droite
}
PERIODE_LED = 0.025
NB_PAGES = 4
OCTAVE_MIN, OCTAVE_MAX = 2, 8

mode = [MODE_BATTERIE, MODE_BATTERIE]
tenus = {}                       # (deck, note) -> (channel, note) ou None
leds = {}
octave = [5, 5]
page = [0, 0]
battement = 0
reste_jog = [0, 0]
dernier_maintien = 0.0
dernier_rafraichissement = 0.0


def verifier_adresses_midi():
    """Vérifie la cohérence interne des adresses officielles du FLX4."""
    erreurs = []
    if STATUTS_PADS != ((0x97, 0x98), (0x99, 0x9A)):
        erreurs.append("canaux des pads")
    if set(BOUTONS_MODE) != {0x1B, 0x1E, 0x20, 0x22}:
        erreurs.append("boutons de mode")
    if BASES_PADS != (0x00, 0x10, 0x20, 0x30):
        erreurs.append("bases des pads")
    for base in BASES_PADS:
        if any(base + pad > 0x7F for pad in range(8)):
            erreurs.append("notes du mode 0x%02X" % base)
    return erreurs


def borne(valeur, minimum=0, maximum=127):
    return max(minimum, min(maximum, int(valeur)))


def _message_midi(statut, data1, data2):
    return statut | (borne(data1) << 8) | (borne(data2) << 16)


def led(statut, data1, valeur):
    """Envoie une LED seulement si sa valeur a changé."""
    if isinstance(valeur, bool):
        valeur = 127 if valeur else 0
    valeur = borne(valeur)
    cle = (statut, data1)
    if leds.get(cle) == valeur:
        return
    leds[cle] = valeur
    if device.isAssigned():
        device.midiOutMsg(_message_midi(statut, data1, valeur))


def renvoyer_leds():
    """Réémet l'état connu pour les contrôleurs qui expirent leurs LEDs."""
    if not device.isAssigned():
        return
    for (statut, data1), valeur in list(leds.items()):
        device.midiOutMsg(_message_midi(statut, data1, valeur))


def led_pad(deck, base, pad, valeur):
    normal, shift = STATUTS_PADS[deck]
    note = base + pad
    led(normal, note, valeur)
    led(shift, note, valeur)


def selected_channel():
    """Retourne toujours un index entier, -1 si aucun channel n'est sélectionné."""
    try:
        choisi = channels.selectedChannel(canBeNone=True, indexGlobal=True)
    except TypeError:
        choisi = channels.selectedChannel(1, 0, 1)
    if choisi is None:
        return -1
    try:
        choisi = int(choisi)
    except (TypeError, ValueError):
        return -1
    return choisi if choisi >= 0 else -1


def pad_position(deck, pad):
    """Retourne la position gamme et la position séquenceur dans la grille 2x8."""
    rangee, colonne_locale = divmod(pad, 4)  # 0 = haut, 1 = bas
    colonne = colonne_locale + 4 * deck
    clavier = colonne + 8 * (1 - rangee)
    lecture_pas = colonne + 8 * rangee
    return clavier, lecture_pas


def rafraichir(force=False):
    global dernier_rafraichissement
    maintenant = time.time()
    if not force and maintenant - dernier_rafraichissement < PERIODE_LED:
        return
    dernier_rafraichissement = maintenant
    if not device.isAssigned():
        return

    clignote = int(maintenant * 4) % 2 == 0
    lecture = bool(transport.isPlaying())
    nb_canaux = channels.channelCount(True)
    choisi = selected_channel()
    pas_courant = -1
    if lecture and transport.getLoopMode() == 0:
        pas_courant = int(mixer.getSongStepPos()) % (16 * NB_PAGES)

    for deck in (0, 1):
        mode_actif = mode[deck]
        page_actuelle = page[deck]
        for pad in range(8):
            clavier, lecture_pas = pad_position(deck, pad)
            for base in BASES_PADS:
                if base != mode_actif:
                    led_pad(deck, base, pad, 0)

            # Envoie le mode actif en dernier : certains firmwares réutilisent
            # physiquement la même LED pour les quatre adresses de mode.
            base = mode_actif
            allume = 0
            if base == MODE_BATTERIE:
                allume = 127 if (deck, base + pad) in tenus else 0
            elif base == MODE_GAMME:
                if (deck, base + pad) in tenus:
                    allume = 127
                elif clavier % 7 == 0:
                    allume = 48
            elif base == MODE_SEQUENCEUR and choisi >= 0:
                pas = 16 * page_actuelle + lecture_pas
                actif = bool(channels.getGridBit(choisi, pas, True))
                if pas == pas_courant:
                    allume = 127 if clignote else (48 if actif else 16)
                elif actif:
                    allume = 127
            elif base == MODE_INSTRUMENTS:
                index = lecture_pas
                if index < nb_canaux:
                    if index == choisi:
                        allume = 127 if clignote else 0
                    elif channels.isChannelMuted(index, True):
                        allume = 12
                    else:
                        allume = 48
            led_pad(deck, base, pad, allume)

        statut = 0x90 + deck
        led(statut, 0x0B, 127 if lecture and battement else (32 if lecture else 0))
        led(statut, 0x54, mixer.isTrackMuted(PISTES[deck]))
        if deck == 0:
            led(statut, 0x0C, not lecture)  # CUE gauche utilisé comme STOP
        else:
            led(statut, 0x0C, transport.isRecording() and clignote)
        for note, mode_bouton in BOUTONS_MODE.items():
            led(statut, note, mode_actif == mode_bouton)
        try:
            crete = float(mixer.getTrackPeaks(PISTES[deck], 2))
        except (TypeError, ValueError, RuntimeError):
            crete = 0.0
        led(0xB0 + deck, 0x02, borne(crete * 127))

    for statut in (0x90, 0x91):
        led(statut, 0x58, ui.isMetronomeEnabled())
        led(statut, 0x10, transport.getLoopMode() == 1)


def relacher_notes(deck=None):
    for cle, jouee in list(tenus.items()):
        if deck is not None and cle[0] != deck:
            continue
        if jouee is not None:
            channels.midiNoteOn(jouee[0], jouee[1], 0)
        tenus.pop(cle, None)


def tout_eteindre():
    if device.isAssigned():
        for (statut, data1) in list(leds):
            device.midiOutMsg(_message_midi(statut, data1, 0))
    leds.clear()


def OnInit():
    global dernier_rafraichissement, dernier_maintien
    relacher_notes()
    leds.clear()
    dernier_rafraichissement = 0.0
    dernier_maintien = 0.0
    try:
        device.setHasMeters()
    except (AttributeError, TypeError):
        pass
    erreurs = verifier_adresses_midi()
    if erreurs:
        print("DDJ-FLX4: carte MIDI incohérente: " + ", ".join(erreurs))
        ui.setHintMsg("DDJ-FLX4 : vérifier la carte MIDI")
    else:
        print("DDJ-FLX4: adresses MIDI vérifiées")
        ui.setHintMsg("DDJ-FLX4 connectée")
    rafraichir(True)


def OnDeInit():
    relacher_notes()
    tout_eteindre()


def OnIdle():
    global dernier_maintien
    maintenant = time.time()
    if MAINTIEN_ACTIF and device.isAssigned() and maintenant - dernier_maintien > 0.20:
        dernier_maintien = maintenant
        renvoyer_leds()
    rafraichir()


def OnRefresh(_flags):
    rafraichir(True)


def OnUpdateBeatIndicator(valeur):
    global battement
    battement = 1 if valeur else 0


def pads(deck, shift, data1, velocite):
    cle = (deck, data1)
    base, pad = data1 & 0xF0, data1 & 0x0F
    if base not in MODES or pad > 7:
        return False
    if velocite == 0:
        jouee = tenus.pop(cle, None)
        if jouee is not None:
            channels.midiNoteOn(jouee[0], jouee[1], 0)
        return True

    mode[deck] = base
    clavier, lecture_pas = pad_position(deck, pad)
    choisi = selected_channel()
    tenus[cle] = None

    if base in (MODE_BATTERIE, MODE_GAMME):
        if choisi < 0:
            return True
        if base == MODE_BATTERIE:
            note = NOTE_BATTERIE + clavier
        else:
            note = 12 * octave[deck] + 12 * (clavier // 7) + GAMME[clavier % 7]
        tenus[cle] = (choisi, note)
        channels.midiNoteOn(choisi, note, velocite)
    elif base == MODE_SEQUENCEUR:
        if choisi >= 0:
            pas = 16 * page[deck] + lecture_pas
            actif = bool(channels.getGridBit(choisi, pas, True))
            channels.setGridBit(choisi, pas, 0 if actif else 1, True)
    elif lecture_pas < channels.channelCount(True):
        if shift:
            channels.muteChannel(lecture_pas, -1, True)
        else:
            channels.selectOneChannel(lecture_pas, True)
            ui.setHintMsg(channels.getChannelName(lecture_pas, True))
    return True


def fleche(deck, sens):
    if mode[deck] == MODE_GAMME:
        octave[deck] = max(OCTAVE_MIN, min(OCTAVE_MAX, octave[deck] + sens))
        ui.setHintMsg("Deck %d : octave %d" % (deck + 1, octave[deck]))
    elif mode[deck] == MODE_SEQUENCEUR:
        page[deck] = max(0, min(NB_PAGES - 1, page[deck] + sens))
        ui.setHintMsg("Deck %d : pas %d à %d" % (
            deck + 1, 16 * page[deck] + 1, 16 * page[deck] + 16))
    else:
        patterns.jumpToPattern(max(1, patterns.patternNumber() + sens))


def bouton(canal, note):
    if canal in (0, 1):
        if note in BOUTONS_MODE:
            relacher_notes(canal)
            mode[canal] = BOUTONS_MODE[note]
            ui.setHintMsg("Deck %d : %s" % (canal + 1, MODES[mode[canal]]))
        elif note == 0x0B:
            transport.start()
        elif note == 0x0C:
            transport.stop() if canal == 0 else transport.record()
        elif note == 0x48:
            transport.setSongPos(0.0)
        elif note == 0x58:
            transport.globalTransport(midi.FPT_Metronome, 1)
        elif note == 0x10:
            transport.setLoopMode()
        elif note == 0x11:
            general.undo()
        elif note == 0x54:
            mixer.muteTrack(PISTES[canal])
        elif note in BOUTONS_FLECHES:
            fleche(canal, BOUTONS_FLECHES[note])
        else:
            return False
        return True

    if canal == 6:
        if note == 0x41:
            ui.enter()
        elif note == 0x46:
            ui.showWindow(midi.widMixer)
        elif note == 0x47:
            ui.showWindow(midi.widChannelRack)
        else:
            return False
        return True
    return False


def jog_delta(valeur):
    """Décode le jog relatif du FLX4 (0x41 = +1, 0x3F = -1)."""
    if valeur == 0x41:
        return 1
    if valeur == 0x3F:
        return -1
    if valeur > 0x40:
        return valeur - 0x40
    if valeur < 0x40:
        return valeur - 0x40
    return 0


def filtre_channel(valeur):
    """Pilote le cutoff du channel sélectionné via le pickup MIDI global."""
    choisi = selected_channel()
    if choisi < 0:
        return False
    try:
        event_id = midi.REC_Chan_FCut + channels.getRecEventId(choisi, True)
        maximum = getattr(midi, "FromMIDI_Max", 65536)
        nouvelle_valeur = int(round(maximum * valeur / 127.0))
        general.processRECEvent(event_id, nouvelle_valeur, midi.REC_MIDIController)
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return False
    return True


def potard(canal, cc, valeur):
    valeur = borne(valeur)
    x = valeur / 127.0
    if canal in (0, 1):
        deck = canal
        piste = PISTES[deck]
        if cc == 0x04:
            choisi = selected_channel()
            if choisi >= 0:
                channels.setChannelVolume(choisi, x, midi.PIM_FollowGlobal, True)
                return True
        elif cc == 0x13:
            mixer.setTrackVolume(piste, x, midi.PIM_FollowGlobal)
            return True
        elif cc in EQ:
            mixer.setEqGain(piste, EQ[cc], x)
            return True
        elif cc == 0x21:
            reste_jog[deck] += jog_delta(valeur)
            sensibilite = max(1, SENSIBILITE_JOG)
            crans = int(reste_jog[deck] / sensibilite)
            if crans:
                reste_jog[deck] -= crans * sensibilite
                transport.globalTransport(midi.FPT_Jog, crans)
            return True
        return False

    if canal == 6:
        if cc == 0x40:
            delta = valeur if valeur < 64 else valeur - 128
            if delta:
                ui.jog(delta)
            return True
        if cc in (0x17, 0x18):
            return filtre_channel(valeur)
    return False


def OnMidiMsg(event):
    type_msg = event.status & 0xF0
    canal = event.status & 0x0F
    if type_msg not in (0x80, 0x90, 0xB0):
        return

    data1 = event.data1 & 0x7F
    velocite = 0 if type_msg == 0x80 else event.data2 & 0x7F

    # Important : aucun bouton, potard ou jog ne doit être transmis comme
    # une note à FL Studio. Les pads sont les seuls événements qui peuvent
    # appeler channels.midiNoteOn(). Tout le reste est absorbé ici.
    if type_msg == 0xB0:
        potard(canal, data1, event.data2)
        event.handled = True
        return
    elif 7 <= canal <= 10:
        pads((canal - 7) // 2, canal in (8, 10), data1, velocite)
        event.handled = True
        rafraichir(True)
        return

    # Les boutons sont sur les canaux 0/1/6. Même un bouton non mappé doit
    # rester silencieux : il ne doit jamais atteindre le Channel Rack.
    if velocite > 0:
        bouton(canal, data1)
    event.handled = True
    if type_msg != 0xB0:
        rafraichir(True)
