# Инструменты и материалы

Каталог коробок с инструментами и материалами. На каждой коробке бирка с QR-кодом,
QR открывает страницу коробки со списком содержимого. На главной — поиск по всем
коробкам («есть ли у меня такое?»).

Сайт: https://nickglasgo.github.io/instrumenty/
Страница коробки: https://nickglasgo.github.io/instrumenty/k/K-001/

## Как устроено

- `boxes.json` — все данные. Коробка: `id` (K-001, латинская K), `title`, `place` (где стоит),
  `updated` (ДД.ММ.ГГГГ), `note`, `items`. Позиция: `name`, `aka` (другие названия для поиска),
  `qty` (можно «~100»), `note`, `main: true` — печатать на бирке 100×100.
- `index.html`, `assets/` — сайт без сборки, данные подгружаются из `boxes.json`.
- `k/<номер>/index.html` — страница коробки (адрес зашит в QR, не менять).
- `labels/` — бирки: PDF точного размера 100×100, 58×58 и 50×50 мм, ZPL для Zebra 203 dpi.
- `tools/make.py` — пересоздаёт страницы коробок и бирки после правки `boxes.json`:

```
pip install -r tools/requirements.txt   # + poppler-utils (pdftoppm) для ZPL
python3 tools/make.py                    # для Zebra 300 dpi: --dpi 300
```

## Печать на Zebra

Принтер Zebra GK420t, 203 dpi, драйвер ZDesigner. PDF: в драйвере размер этикетки
как у заправленного рулона (100×100, 58×58 или 50×50 мм), Left Position и Label Top 0,
масштаб 100 %, без «подогнать по размеру». ZPL отправляется на принтер как есть
(Zebra Setup Utilities, «Открыть связь с принтером», «Отправить файл»).

Шрифты PT Sans — лицензия SIL OFL (`tools/fonts/OFL.txt`).
