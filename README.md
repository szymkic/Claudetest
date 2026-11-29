# claudetest – bot do kategoryzacji filmów na Discordzie

Film (link lub wgrany plik) wrzucony na kanał wejściowy dostaje od bota
reakcje-tagi. Kliknięcie reakcji przenosi film na kanał przypisany do tego
taga. Pliki są pobierane i wgrywane ponownie (Discord nie pozwala przenosić
wiadomości), a oryginał jest usuwany.

## Konfiguracja

1. W [Discord Developer Portal](https://discord.com/developers/applications)
   utwórz aplikację i bota, skopiuj token.
2. W zakładce **Bot** włącz **Message Content Intent**.
3. Zaproś bota na serwer (OAuth2 → URL Generator → scope `bot`) z uprawnieniami:
   View Channels, Send Messages, Attach Files, Add Reactions,
   Read Message History, Manage Messages (do usuwania oryginałów).
4. Skopiuj pliki przykładowe i uzupełnij:
   ```
   cp .env.example .env              # wpisz DISCORD_TOKEN
   cp config.example.json config.json  # wpisz ID kanałów i emoji
   ```
   ID kanału: tryb dewelopera w Discordzie → prawy klik na kanał → Kopiuj ID.
5. Uruchom:
   ```
   pip install -r requirements.txt
   python bot.py
   ```

## config.json

Zamiast pliku możesz ustawić zmienną środowiskową `CONFIG_JSON` z całą
zawartością `config.json` (przydatne na hostingu bez dostępu do plików).
Ma ona pierwszeństwo przed plikiem.

- `inbox_channel_ids` – kanały, na których bot nasłuchuje filmów.
- `tags` – emoji → `{ "name", "channel_id" }` (kanał docelowy).
- `delete_original` – czy usuwać oryginał po przeniesieniu (domyślnie `true`).

## Uwagi

- Rozpoznaje pliki wideo (mp4, mov, webm, mkv, avi, m4v) oraz linki m.in. do
  YouTube, Vimeo, Twitch, TikTok, Streamable.
- Plik większy niż limit serwera nie jest wgrywany ponownie: bot wysyła link
  do niego, a oryginał zostaje.
