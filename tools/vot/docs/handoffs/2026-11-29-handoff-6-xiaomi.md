# Handoff 6 — MiTV (Xiaomi ATV s4), 2026-11-29

Продолжение `2026-11-28-handoff-5.md`. Ниже — то, что проверено на живом
`MiTV-AYFR0` (Android TV 14), CDP через
`--remote-debugging-socket-name=cobalt_vot_devtools`. Это первая сессия на
Xiaomi после TCL, поэтому все числа собраны заново.

## Setup

* Устройство: `MiTV-AYFR0`, Android TV 14, `192.168.0.146:5555`.
* Пакет `io.gh.reisxd.tizentube.cobalt.vot`, UID приложения `10114`; UID добавлен
  в белый список ByeByeDPI, иначе мост VOT к
  `vtrans.s3-private.mds.yandex.net` режется.
* Сборка: `Cobalt/27.lts.10.1041864-devel`, `Xiaomi_ATV_s4_2021`, бандл VOT
  1.12.10.
* APK: `Cobalt.apk` из `/home/qwe/build/cobalt-vot/src/out/android-arm_devel/apks/`,
  sha256 `e8b83b95e48441d8414cc5c911437276278b8ca8cd869fd37f4e49546d84d741`,
  120 645 849 байт. sha256 файла на устройстве совпал с локальным.
* CDP поднят так: `am force-stop` пакета, затем
  `am start -n io.gh.reisxd.tizentube.cobalt.vot/dev.cobalt.app.MainActivity --esa commandLineArgs '--remote-debugging-socket-name=cobalt_vot_devtools'`,
  затем `adb forward tcp:9345 localabstract:cobalt_vot_devtools`.
* `/json/version` отдал `Android-Package: io.gh.reisxd.tizentube.cobalt.vot`,
  `Cobalt/27.lts.10.1041864-devel`, `Xiaomi_ATV_s4_2021`.

## Confirmed

* **Кнопка есть в панели плеера.**
  `yt-button-container[aria-label="Озвучка"]`: 72×72,
  `hybridnavfocusable="true"`, `data-vot-tv-icon="volume_up"`,
  `aria-pressed="false"`, `data-vot-status="none"`.
* **Фокус достижим реальным D-pad.** С «Подписаться» 4×`KEYCODE_DPAD_LEFT` →
  `document.activeElement` становится нашей кнопкой, появляется класс обводки
  (`… lu66D`), rect `[96,753,72,72]`.
* **Активация работает.** `KEYCODE_DPAD_CENTER` → `aria-pressed="true"`,
  `data-vot-status="success"`, у VOT `segmented-button[data-status]="success"`.
  Повторное нажатие → `aria-pressed="false"`, `status="none"`. Видео при этом
  **не** встаёт на паузу: `video.paused=false`, `currentTime` растёт.

## Blocker: MP3

`<audio>` создаётся (`new Audio(url)`, `crossOrigin="anonymous"`, src
`vtrans.s3-private.mds.yandex.net/tts/prod/<id>.mp3`), но:

* `error.code=4` (`MEDIA_ERR_SRC_NOT_SUPPORTED`), `readyState=0`,
  `currentTime` не растёт, `paused=false`;
* тот же файл через `fetch` → HTTP 200, `content-type: audio/mpeg`,
  19 256 259 байт, первые байты `ID3`;
* `blob:` URL в том же документе → снова `error.code=4`;
* `AudioContext.decodeAudioData` на этих байтах → `EncodingError`;
* при этом WAV декодируется (`ok 0.50s`), `MediaSource.isTypeSupported('audio/mpeg')=true`,
  `audio/mp4; codecs="mp4a.40.2"` = true, `audio/ogg; codecs="vorbis"` = false,
  а `canPlayType('audio/mpeg')='probably'` врёт.

Вывод: в этой сборке нет mp3-декодера, ровно как на TCL. Маппинг mime и CSP тут
ни при чём. Отслеживается карточкой `t_54461e75` (доска `tizentube-vot`).

## Layout defect

* Клон уходит в левый кластер ряда (`x=96`), слева от «Канал».
* На проверенных роликах (`iG9CE55wbtY`, `dQw4w9WgXcQ`) «Субтитры» в панели
  отсутствуют, поэтому `ensurePlacement()` не находит CC-анкер.
* На `iG9CE55wbtY` клон клонировался с кнопки-аватара канала (внутри
  `yt-avatar-icon`, визуально логотип канала), на `dQw4w9WgXcQ` — с `yt-icon`+svg
  (глиф `volume_up`).
* Внешний вид кнопки при отсутствии CC-кнопки нестабилен.

## Network notes

* CSP чиста по медиа: ошибок `media-src`/`connect-src` в консоли нет, есть
  только `style-src` и ошибки самого YouTube.
* Запросы VOT (`session/create`, `video-translation/translate`) идут через
  нативный мост `cobalt/shell/browser/vot_net_bridge.cc`, поэтому в page-level
  Network API их не видно.
* Успех подтверждается косвенно: `data-status="success"` и валидный mp3
  (HTTP 200, 19 МБ) на CDN.

## Next

* Искать mp3-декодер в Cobalt: конфигурация ffmpeg/демуксера для
  `audio/mpeg`, проверить, что он вообще собран в `android-arm_devel`.
* Либо перекодировать поток VOT в поддерживаемый контейнер (например,
  `audio/mp4; codecs="mp4a.40.2"`), либо вообще не полагаться на `<audio>`.
* Починить выбор анкер-кнопки при отсутствии CC: fallback на «Настройки»/
  «Канал» и стабильный глиф вместо клона аватара.
* Проверить пункт «Активация» на втором ролике, чтобы отделить поведение
  панели от конкретного видео.

## References

* `2026-11-27-handoff-1.md`, `2026-11-27-handoff-2.md`
* `2026-11-28-handoff-3.md`, `2026-11-28-handoff-4.md`,
  `2026-11-28-handoff-5.md`
* `../../dev/README.md` — скрипты оператора и порядок подъёма CDP
* карточка `t_54461e75` (доска `tizentube-vot`)
