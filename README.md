# RabbitGram

Неофициальный клиент Telegram для iOS, сборка для личной проверки. Не связан с Telegram.

Здесь лежат только файл сборки и мелкие правки. Исходники берутся при сборке из
[TelegramMessenger/Telegram-iOS](https://github.com/TelegramMessenger/Telegram-iOS), коммит указан в `.github/workflows/build.yml`.

## Что изменено
- своё название и иконка;
- отключены расширения (виджеты, «Поделиться» и другие);
- ключи API читаются из `Info.plist`, а не вшиваются при сборке;
- если при подписи пропала App Group, данные хранятся в личной папке приложения;
- кролик на поднятом указательном пальце в кружках (отключается в «Данные и память»);
- `.q` в ответ на сообщение отправляет картинку-цитату.

Новые файлы лежат в `source/`, правки исходников Telegram делает `tools/patch_source.py`.

## Как собрать
1. Actions → Build Telegram → Run workflow. Если времени не хватило, запустить ещё раз: сборка продолжится с кэша.
2. Скачать артефакт `RabbitGram-no-keys` и распаковать. Без ключей войти в аккаунт в этом приложении нельзя.
3. Вписать свои `api_id` и `api_hash` с https://my.telegram.org/apps в `keys.txt`:

   ```
   api_id=...
   api_hash=...
   ```
4. `python tools/ipa_tool.py keys RabbitGram-no-keys.ipa RabbitGram.ipa keys.txt`
5. Подписать `RabbitGram.ipa` своим Apple ID и установить.

`keys.txt` и готовый IPA с ключами никому не передавать и в репозиторий не добавлять.
