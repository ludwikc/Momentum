# Momentum na Atlasie

Na Atlasie przygotowana jest lokalna kopia kodu z Mikrusa w `~/git/Momentum` na gałęzi `main`. Punktem wyjścia był commit `d1a3fbc`. Na Atlasie działa Ollama. Od 23.12.2026 bot produkcyjny działa na Atlasie, a Mikrus jest zapasem (usługa wyłączona).

## Kontrola bez logowania do Discorda

```sh
cd ~/git/Momentum
ollama list
venv/bin/python scripts/check_ollama.py
ollama ps
venv/bin/python -m pytest -q
```

Jakość odpowiedzi na 20 typowych sytuacjach pokazuje `venv/bin/python scripts/eval_local.py` (wycinek: `CASES=3:9`).

Skrypt `check_ollama.py` wysyła symulowaną wiadomość prywatną przez funkcję obsługi wiadomości Momentum. Używa prawdziwego modelu lokalnego, zastępuje odpowiedzi narzędzi danymi testowymi i przechwytuje odpowiedź przed wysłaniem. Klucz OpenAI usuwa tylko ze środowiska procesu testowego.

## Przy przenoszeniu bota

Zachowaj poniższe wpisy w lokalnym pliku `~/git/Momentum/.env` podczas scalania konfiguracji z Mikrusa. Plik jest pomijany w Git.

```dotenv
MOMENTUM_LLM_PROVIDER=ollama
MOMENTUM_OLLAMA_MODEL=qwen3.5:9b
MOMENTUM_OLLAMA_CHAT_MODEL=bielik-8k
MOMENTUM_STT_PROVIDER=mlx
MOMENTUM_VOICE_LIVE=off
```

- Uruchamiaj tę kopię bezpośrednio w macOS w środowisku `venv` z Pythonem 3.12. Klient łączy się z `http://127.0.0.1:11434/v1`. Wewnątrz kontenera ten adres wskazywałby na sam kontener.
- Nie ustawiaj globalnego `OPENAI_BASE_URL` na Ollamę. Generowanie odpowiedzi, powitań, szkiców administracyjnych i podsumowań używa Qwena. Błąd lokalnego modelu nie przełącza czatu na płatne API. Przy przeciążeniu po 8 sekundach bot może użyć gotowego powitania.
- Lokalnie działają też transkrypcja (mlx-whisper w procesie potomnym) i coaching (wyszukiwanie w `data/knowledge.jsonl`, bez embeddingów i bez Supabase). OpenAI jest potrzebne tylko do mówionych odpowiedzi na kanale głosowym, dlatego `MOMENTUM_VOICE_LIVE=off`.
- Dane i klucze z Mikrusa są skopiowane, a FFmpeg i opus zainstalowane z Homebrew (`opus_loader.py` wskazuje botowi bibliotekę).
- Przełączenie robi `deploy/atlas/cutover.sh`: `check` niczego nie zmienia, `go` zatrzymuje bota na Mikrusie i uruchamia go na Atlasie, `rollback` cofa. `go` wykonano 23.12.2026, `rollback` nie był jeszcze uruchamiany.
- Pamięć: 9B zajmuje ok. 8 GB z 16 GB. Gdy Atlas zacznie mocno używać pliku wymiany, wróć do `qwen3.5:4b` (słabsze odpowiedzi).
- Przy przełączeniu unikaj równoczesnej pracy dwóch kopii bota z tym samym tokenem. Po uruchomieniu sprawdź wiadomość prywatną, przywołanie na kanale, coaching i nagrywanie. W razie problemów zatrzymaj kopię na Atlasie przed wznowieniem usługi na Mikrusie.
- Aby wrócić do OpenAI dla tekstu, ustaw `MOMENTUM_LLM_PROVIDER=openai`, zapewnij `OPENAI_API_KEY` i zrestartuj proces bota.

## Usługa Ollamy

LaunchAgent `~/Library/LaunchAgents/local.atlas.ollama.plist` startuje po zalogowaniu użytkownika. Po restarcie Maca nadal potrzebne jest odblokowanie FileVault i zalogowanie. Ollama słucha wyłącznie na lokalnym adresie, ma wyłączone funkcje chmurowe, kontekst 32 768 tokenów, jedno równoległe żądanie i zwalnia model po 5 minutach bezczynności. Długie transkrypcje kod dzieli na części.

```sh
launchctl print gui/$(id -u)/local.atlas.ollama
curl -fsS http://127.0.0.1:11434/api/version
tail -n 20 "$HOME/Library/Application Support/Atlas/ollama.log"
```

Plik `Momentum-Ollama.patch` jest dodatkową kopią zmian kodu bez sekretów. Zmiany są już zastosowane na Atlasie. W świeżej kopii bazowego commita można je odtworzyć poleceniem `git apply /ścieżka/do/Momentum-Ollama.patch`. Odtworzenie samego kodu nie instaluje modelu, środowiska ani usługi systemowej.

## Dwa modele (od 24.12.2026)

Zwykłe rozmowy prowadzi Bielik (`bielik-8k`), a coaching, spotkania, pytania o komendy, obrazki i podsumowania `qwen3.5:9b`. W pamięci jest zawsze jeden (`OLLAMA_MAX_LOADED_MODELS=1`), więc pierwsza odpowiedź po zmianie trwa dłużej. Powrót do jednego modelu: usuń `MOMENTUM_OLLAMA_CHAT_MODEL` z `.env` i zrestartuj bota.

Odtworzenie modelu rozmów:

```bash
ollama create bielik-8k -f deploy/atlas/bielik-8k.Modelfile
```
