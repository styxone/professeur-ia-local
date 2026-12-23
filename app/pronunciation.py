"""Token-count-preserving phonetic pronunciation normalizer for French IT/technical TTS.

Keeps displayed text 100% authentic on screen while guiding French TTS voices
(Microsoft Edge Vivienne/Rémy, Kokoro Siwis, Piper, Windows, Gemini) to pronounce
English/IT technical terms cleanly (e.g., Intune -> Ine-tioune, Entra ID -> Entra Aï-Di,
Cloud -> Claoude for local French voices).

Every rule preserves the exact whitespace-separated token count so Edge WordBoundary
karaoke timings remain locked 1-to-1 onto the original display tokens.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import storage

# Tier 1: Applied to ALL French TTS engines (including Edge Multilingual Vivienne/Rémy)
# Multi-word phrases come first; every replacement has the EXACT same number of spaces as its match.
COMMON_FR_TECH_RULES: list[tuple[str, str]] = [
    # Multi-word (2 tokens -> 2 tokens)
    (r"\bEntra\s+ID\b", "Entra Aï-Di"),
    (r"\bAzure\s+AD\b", "Azur A-D"),
    (r"\bZero\s+Trust\b", "Zéro Treuste"),
    # Single-word (1 token -> 1 token, no spaces!)
    (r"\bIntune\b", "Inn-tioune"),
    (r"\bAutopilot\b", "Auto-païlote"),
    (r"\bCopilot\b", "Co-païlote"),
    (r"\bPowerShell\b", "Paouer-Chèle"),
    (r"\bSharePoint\b", "Chère-Poynte"),
    (r"\bOneDrive\b", "Ouane-Draïve"),
    (r"\bBitLocker\b", "Bite-Lokeur"),
    (r"\bServiceNow\b", "Service-Naou"),
    (r"\bGitHub\b", "Guite-Heube"),
    (r"\bEndpoints\b", "End-poyntes"),
    (r"\bEndpoint\b", "End-poynte"),
    (r"\bRansomwares\b", "Ransome-Ouères"),
    (r"\bRansomware\b", "Ransome-Ouère"),
    (r"\bMalwares\b", "Mal-Ouères"),
    (r"\bMalware\b", "Mal-Ouère"),
    (r"\bPhishing\b", "Fichingue"),
    (r"\bFirewalls\b", "Faïeur-Ouôles"),
    (r"\bFirewall\b", "Faïeur-Ouôle"),
    (r"\bKubernetes\b", "Kouber-nétèsse"),
    (r"\bDevOps\b", "Dève-Opse"),
    (r"\bWorkflows\b", "Oueurk-flôze"),
    (r"\bWorkflow\b", "Oueurk-flô"),
    (r"\bFrameworks\b", "Frème-Oueurkes"),
    (r"\bFramework\b", "Frème-Oueurke"),
    (r"\bOn-premises\b", "Onn-prémisse"),
    (r"\bOn-premise\b", "Onn-prémisse"),
    (r"\bBYOD\b", "B-Y-O-D"),
    (r"\bMDM\b", "M-D-M"),
    (r"\bMAM\b", "M-A-M"),
    (r"\bGPM\b", "G-P-M"),
    # Agent 8 (owner video 11): « GAM » was read « dame » / « D-AM »
    (r"\bGAM\b", "G-A-M"),
    (r"\bSDK\b", "S-D-K"),
    (r"\bTPM\b", "T-P-M"),
    (r"\bGPA\b", "G-P-A"),
    (r"\bMFA\b", "M-F-A"),
    (r"\bSSO\b", "S-S-O"),
    (r"\bRBAC\b", "R-B-A-C"),
    (r"\bVPN\b", "V-P-N"),
    (r"\bVLAN\b", "V-LAN"),
    (r"\bHTTPS\b", "H-T-T-P-S"),
    (r"\bHTTP\b", "H-T-T-P"),
    (r"\bDHCP\b", "D-H-C-P"),
    (r"\bDNS\b", "D-N-S"),
    (r"\bAPI\b", "A-P-I"),
    (r"\bSQL\b", "S-Q-L"),
    (r"\bSSH\b", "S-S-H"),
    (r"\bRDP\b", "R-D-P"),
    (r"\bIAM\b", "I-A-M"),
    (r"\bSIEM\b", "S-I-E-M"),
    (r"\bEDR\b", "E-D-R"),
    (r"\bXDR\b", "X-D-R"),
    (r"\bSLA\b", "S-L-A"),
    (r"\bITSM\b", "I-T-S-M"),
    (r"\bCMDB\b", "C-M-D-B"),
    (r"\bSaaS\b", "Sasse"),
    (r"\bPaaS\b", "Passe"),
    (r"\bIaaS\b", "I-A-A-S"),
    (r"\bCI/CD\b", "C-I-C-D"),
]

# Tier 2: Extra rules for pure French offline engines (Kokoro ff_siwis, Piper, Windows FR)
# that lack Edge Multilingual's built-in English loanword dictionary.
LOCAL_FR_EXTRA_RULES: list[tuple[str, str]] = [
    (r"\bActive\s+Directory\b", "Active Daïrectori"),
    (r"\bClouds\b", "Claoudes"),
    (r"\bCloud\b", "Claoude"),
    (r"\bWindows\b", "Ouindôze"),
    (r"\bTeams\b", "Timze"),
    (r"\bEdge\b", "Èdje"),
    (r"\bOutlook\b", "Aout-louke"),
    (r"\bOffice\b", "Ofisse"),
    (r"\bDefender\b", "Di-fenndeur"),
    (r"\bDashboards\b", "Dach-bordes"),
    (r"\bDashboard\b", "Dach-borde"),
    (r"\bBackups\b", "Bak-eupes"),
    (r"\bBackup\b", "Bak-eupe"),
    (r"\bDocker\b", "Dokeur"),
    (r"\bStreaming\b", "Strimingue"),
    (r"\bPrompts\b", "Promptes"),
    (r"\bPrompt\b", "Prompte"),
    (r"\bTokens\b", "Tokènes"),
    (r"\bToken\b", "Tokène"),
    (r"\bLogin\b", "Log-ine"),
    (r"\bDevices\b", "Divaïsses"),
    (r"\bDevice\b", "Divaïsse"),
    (r"\bBrowser\b", "Braouzeur"),
    (r"\bCompliance\b", "Complaïance"),
    (r"\bTenants\b", "Ténantes"),
    (r"\bTenant\b", "Ténante"),
    (r"\bUpdate\b", "Eupe-dète"),
    (r"\bUpgrade\b", "Eupe-grède"),
    (r"\bOnline\b", "Onn-laïne"),
    (r"\bOffline\b", "Of-laïne"),
    (r"\bOnboarding\b", "Onn-bordingue"),
    (r"\bManager\b", "Manadjeur"),
    (r"\bApps\b", "Apse"),
    (r"\bApp\b", "Ape"),
    (r"\bE-mails\b", "I-mèles"),
    (r"\bE-mail\b", "I-mèle"),
    (r"\bEmails\b", "I-mèles"),
    (r"\bEmail\b", "I-mèle"),
    (r"\bSmart\b", "Smarte"),
    (r"\bPatch\b", "Patche"),
]

_COMPILED_COMMON = [(re.compile(pat, re.IGNORECASE), repl) for pat, repl in COMMON_FR_TECH_RULES]
_COMPILED_LOCAL_EXTRA = [(re.compile(pat, re.IGNORECASE), repl) for pat, repl in LOCAL_FR_EXTRA_RULES]

def _custom_path() -> Path:
    return storage.HOME / "pronunciation.json"


_custom_cache: tuple[str, float, list[tuple[re.Pattern, str]]] = ("", 0.0, [])


def _load_custom_rules() -> list[tuple[re.Pattern, str]]:
    global _custom_cache
    custom_path = _custom_path()
    if not custom_path.is_file():
        return []
    try:
        mtime = custom_path.stat().st_mtime
        key = str(custom_path)
        if key == _custom_cache[0] and mtime == _custom_cache[1]:
            return _custom_cache[2]
        raw = json.loads(custom_path.read_text(encoding="utf-8-sig"))
        if not isinstance(raw, dict):
            return []
        compiled: list[tuple[re.Pattern, str]] = []
        for term, phonetic in raw.items():
            t_str = str(term or "").strip()
            p_str = str(phonetic or "").strip()
            if not t_str or not p_str:
                continue
            # Keep token-count safety for single-word custom rules
            if len(t_str.split()) == 1 and len(p_str.split()) > 1:
                p_str = "-".join(p_str.split())
            compiled.append((re.compile(r"\b" + re.escape(t_str) + r"\b", re.IGNORECASE), p_str))
        _custom_cache = (key, mtime, compiled)
        return compiled
    except Exception:
        return []


def prepare_speech_text(text: str, language: str = "fr", engine: str = "edge") -> str:
    """Apply phonetic respelling for natural technical pronunciation while preserving token count."""
    if not text or language != "fr":
        return text
    out = text
    for pattern, repl in _load_custom_rules():
        out = pattern.sub(repl, out)
    for pattern, repl in _COMPILED_COMMON:
        out = pattern.sub(repl, out)
    if engine in ("kokoro", "local"):
        for pattern, repl in _COMPILED_LOCAL_EXTRA:
            out = pattern.sub(repl, out)
    return out
