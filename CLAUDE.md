# Consignes pour Claude

- Projet : script MIDI Python pour Pioneer DDJ-FLX4 et FL Studio.
- Ne jamais laisser un bouton, un jog, un fader ou un potard produire une note MIDI.
- Seuls les événements de pads sur les canaux MIDI 7 à 10 peuvent appeler `channels.midiNoteOn`.
- Toute modification de la carte MIDI doit être comparée à la documentation officielle Pioneer.
- Après chaque modification, exécuter :
  - `python -m py_compile device_DDJ-FLX4.py`
  - `python tests/test_device_DDJ_FLX4.py`
- Préserver les réglages utilisateur en haut du script, notamment `SENSIBILITE_JOG` et `MAINTIEN_ACTIF`.
- Ne pas publier de changement matériel ou de nouveau mapping sans l'expliquer dans le README.

