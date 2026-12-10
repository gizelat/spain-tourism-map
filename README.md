# Where tourists go in Spain

An animated, comic-book style map of tourists in each of Spain's autonomous communities, month by month.

![map](output/spain_comic_map.gif)

There's also an [MP4 version](output/spain_comic_map.mp4) for Instagram, since it doesn't play GIFs.

Three regions (Cataluña, Andalucía and Madrid) took 46% of Spain's 153M tourists in 2025.

## Data

- Tourists: [INE table 2941](https://www.ine.es/jaxiT3/Tabla.htm?t=2941), guests in hotels, apartments,
  campsites, rural stays and hostels, by autonomous community and month.
- Borders: [spain-provinces.geojson](https://github.com/codeforgermany/click_that_hood) from click_that_hood.
- Font: [Bangers](https://fonts.google.com/specimen/Bangers) (Google Fonts).

## Run it

```
pip install -r requirements.txt
python comic_map.py
```

Options: `--year 2024` for a different year, `--speed 1.2` for seconds per month, `--out file.gif`.

The Canary Islands are moved closer to the mainland to fit on the map.
