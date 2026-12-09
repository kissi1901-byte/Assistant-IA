"""Voix : lecture à voix haute (voix Windows, aucune installation) et
reconnaissance vocale locale (faster-whisper, sur le processeur)."""
import logging
import queue
import threading
import time

import numpy as np

from .config import CFG

log = logging.getLogger("voice")

# ---------------------------------------------------------------- lecture ---

SVSF_ASYNC = 1
SVSF_PURGE = 2


SPEEDS = {"lente": -3, "normale": -1, "rapide": 1}  # vitesse SAPI (-10 à 10)


def voice_name(tok):
    """« Microsoft Julie - French (France) » -> « Microsoft Julie »."""
    return tok.GetDescription().split(" - ")[0].replace(" Desktop", "").strip()


def installed_voices(voice):
    """Voix installées pour les langues de l'assistant : {"fr": [(nom, jeton)], "nl": [...], ...}.
    Les voix « OneCore » de Windows 10/11 (Julie, Paul, Bart...), plus naturelles,
    passent en premier ; un même nom n'apparaît qu'une fois."""
    import comtypes.client

    tokens = []
    try:
        cat = comtypes.client.CreateObject("SAPI.SpObjectTokenCategory")
        cat.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices", False)
        tokens += list(cat.EnumerateTokens())
    except Exception:
        log.info("Voix OneCore non disponibles")
    tokens += list(voice.GetVoices())
    from . import i18n

    found = {code: [] for code in i18n.NAMES}
    for tok in tokens:
        try:
            lang = i18n.lang_of_lcid(int(tok.GetAttribute("Language").split(";")[0], 16))
        except Exception:
            continue
        if lang not in found:
            continue
        name = voice_name(tok)
        if lang and name not in [n for n, _ in found[lang]]:
            found[lang].append((name, tok))
    return found


def pick(found, lang, preferred=""):
    """La voix choisie à l'installation, sinon la première de la langue."""
    choices = found.get(lang, [])
    for name, tok in choices:
        if preferred and preferred.lower() in name.lower():
            return tok
    return choices[0][1] if choices else None


def list_voices():
    """Pour l'outil de configuration : {"fr": [noms], "nl": [noms]}."""
    import comtypes
    import comtypes.client

    comtypes.CoInitialize()
    voice = comtypes.client.CreateObject("SAPI.SpVoice")
    return {lang: [n for n, _ in v] for lang, v in installed_voices(voice).items()}


def preview(name, lang, speed, text):
    """Fait entendre une voix (outil de configuration). Bloque jusqu'à la fin."""
    import comtypes
    import comtypes.client

    comtypes.CoInitialize()
    voice = comtypes.client.CreateObject("SAPI.SpVoice")
    tok = pick(installed_voices(voice), lang, name)
    if tok is None:
        return False
    voice.Voice = tok
    voice.Rate = SPEEDS.get(speed, -1)
    voice.Speak(text, 0)
    return True


class Speaker(threading.Thread):
    """Voix Windows (SAPI), choisie à l'installation (Configurer.bat)."""

    def __init__(self):
        super().__init__(daemon=True)
        self.q = queue.Queue()
        self.ok = False

    def run(self):
        import comtypes
        import comtypes.client

        from . import i18n

        comtypes.CoInitialize()
        try:
            voice = comtypes.client.CreateObject("SAPI.SpVoice")
            found = installed_voices(voice)
            voices = {lang: pick(found, lang, CFG["voix"].get(f"voix_{lang}", "")) for lang in found}
            for lang, tok in voices.items():
                if tok is not None:
                    log.info("Voix %s : %s", lang, voice_name(tok))
            voice.Rate = int(CFG["voix"]["vitesse_lecture"])
            self.ok = True
        except Exception:
            log.exception("Voix Windows indisponible")
            return
        current = None
        while True:
            cmd, text = self.q.get()
            try:
                if cmd == "say":
                    tok = voices.get(i18n.LANG)
                    if tok is None:
                        # pas de voix dans cette langue : mieux vaut se taire que mal prononcer
                        log.warning("Aucune voix installée pour la langue %s", i18n.LANG)
                        continue
                    if current is not tok:
                        voice.Voice = tok
                        current = tok
                    voice.Speak(text, SVSF_ASYNC | SVSF_PURGE)
                else:
                    voice.Speak("", SVSF_ASYNC | SVSF_PURGE)
            except Exception:
                log.exception("Erreur de lecture vocale")

    def say(self, text):
        if text:
            self.q.put(("say", text))

    def stop(self):
        self.q.put(("stop", ""))


# ---------------------------------------------------------- reconnaissance ---

RATE = 16000
BLOCK = 0.1  # secondes


class Listener:
    def __init__(self):
        self._model = None
        self._load_lock = threading.Lock()
        self._stop = threading.Event()
        self.ready = False

    def preload(self):
        with self._load_lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                name = CFG["voix"]["reconnaissance_modele"]
                log.info("Chargement de la reconnaissance vocale (%s)", name)
                self._model = WhisperModel(name, device="cpu", compute_type="int8")
                self.ready = True
        return self._model

    def stop(self):
        self._stop.set()

    def record(self, max_seconds=15, silence_after=1.6):
        """Enregistre jusqu'à un silence après la parole, ou un clic sur « stop »."""
        import sounddevice as sd

        self._stop.clear()
        frames = []
        n = int(RATE * BLOCK)
        noise = []
        spoke = False
        silent_for = 0.0
        start = time.time()
        with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=n) as stream:
            while not self._stop.is_set() and time.time() - start < max_seconds:
                data, _ = stream.read(n)
                block = data[:, 0].copy()
                frames.append(block)
                rms = float(np.sqrt(np.mean(block ** 2)))
                elapsed = time.time() - start
                if elapsed < 0.5:
                    noise.append(rms)
                    continue
                threshold = max(0.012, 3.0 * (np.median(noise) if noise else 0.004))
                if rms > threshold:
                    spoke = True
                    silent_for = 0.0
                elif spoke:
                    silent_for += BLOCK
                    if silent_for >= silence_after:
                        break
        audio = np.concatenate(frames) if frames else np.zeros(0, dtype="float32")
        return audio, spoke

    def listen(self):
        model = self.preload()
        audio, spoke = self.record()
        if audio.size < RATE * 0.5:
            return ""
        from . import i18n

        segments, _ = model.transcribe(
            audio, language=i18n.LANG, beam_size=1, vad_filter=True,
            initial_prompt=i18n.per_lang(i18n.WHISPER_HINT),
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        log.info("Entendu : %r (parole détectée=%s)", text, spoke)
        return text
