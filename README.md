# DDJ-FLX4 pour FL Studio

Script MIDI Python pour utiliser un Pioneer DDJ-FLX4 avec FL Studio.

## Fonctionnement

- seuls les pads MIDI des canaux 7 à 10 peuvent jouer des notes ;
- les boutons, faders, jogs et potards sont consommés par le script et pilotent FL Studio ;
- quatre modes de pads : batterie, gamme de do majeur, séquenceur 16 pas et instruments ;
- LEDs des pads, Play, mute, mode Song, métronome, enregistrement et vumètres ;
- pickup global utilisé pour les faders et le filtre du channel sélectionné.

## Installation dans FL Studio

1. Copier `device_DDJ-FLX4.py` dans le dossier des scripts MIDI de FL Studio.
2. Dans MIDI Settings, activer le DDJ-FLX4 en Input et en Output.
3. Utiliser le même numéro de port pour Input et Output.
4. Sélectionner le script comme Controller type, puis recharger le script ou redémarrer FL Studio.

## Vérification locale

```powershell
python -m py_compile device_DDJ-FLX4.py
python tests/test_device_DDJ_FLX4.py
```

Le test simule les modules FL Studio. Le test matériel des LEDs doit être fait avec le DDJ-FLX4 branché.

