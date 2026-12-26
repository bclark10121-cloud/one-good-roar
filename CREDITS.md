# Credits

One Good Roar is an original game. Its code, rides, rider, start screen, sound effects and art are made for it. No personal names here (G1.11).

Unofficial fan project, not tied to any school.

## Map

- Streets, walks, buildings and places: (c) OpenStreetMap contributors, ODbL 1.0. https://www.openstreetmap.org/copyright
  Changes: cut to the campus and downtown, turned into meters, thinned out and baked into the game's own files. The baked map files are offered under the same licence, ODbL 1.0. https://opendatacommons.org/licenses/odbl/1-0/ Get them and the scripts that make them in the `map` folder of https://github.com/bclark10121-cloud/one-good-roar
- Heights: USGS 3DEP, U.S. Geological Survey. Public domain. https://www.usgs.gov/3d-elevation-program

## Music (found through the Patch.gg asset library)

- Start screen: "Nile's Blues" by Kevin MacLeod (incompetech.com, https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100610).
  Licensed Creative Commons Attribution 4.0 International. https://creativecommons.org/licenses/by/4.0/
  Changes: converted from MP3 to Ogg Vorbis, silence trimmed from both ends for looping, a short fade at the end, volume lowered, credit added to the Ogg comments.
- Riding: "Long Stroll" by Kevin MacLeod (incompetech.com, https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100174).
  Licensed Creative Commons Attribution 4.0 International. https://creativecommons.org/licenses/by/4.0/
  Changes: converted from MP3 to Ogg Vorbis, silence trimmed from both ends for looping, a short fade at the end, volume raised, credit added to the Ogg comments.

The artist does not endorse this game.

- Graduation: the slow tune of "Pomp and Circumstance March No. 1" by Edward Elgar, 1901. Public domain. Played by this game's own bells in code (`tools/make_graduation.py`). No recording and no modern arrangement was used.

## Stars

- Star positions and brightness: d3-celestial by Olaf Frohn (https://github.com/ofrohn/d3-celestial), BSD 3-Clause, from the Extended Hipparcos Compilation (Anderson and Francis, 2012). The notice is in `data/BSD-d3-celestial.txt`. Line art is our own.

## Font

- Limelight by Sorkin Type Co. SIL Open Font License 1.1. The licence text is in `fonts/OFL-limelight.txt`.

The painted shop signs downtown (`art/downtown/shop_signs.png`) use these too. Only the painted letters are in the game, not the fonts.

- SIL Open Font License 1.1 (https://openfontlicense.org): Righteous and Marcellus by Astigmatic, Coustard by The Coustard Project Authors (Vernon Adams), Graduate by Eduardo Tunni, Lilita One by Juan Montoreano, Lora by The Lora Project Authors (Cyreal), Sniglet by Haley Fiege with Brenda Gallo and Pablo Impallari, Fraunces by The Fraunces Project Authors, Space Mono by The Space Mono Project Authors, Cinzel Decorative by Natanael Gama, Rammetto One by The Rammetto Project Authors.
- Apache License 2.0 (https://www.apache.org/licenses/LICENSE-2.0): Chewy by Font Diner, Inc DBA Sideshow.

## Made for this game

- Sound effects made in code with the `make_*.py` scripts in `tools/`. That covers the bells, the rides, the squirrels, the lions, the eagle, the food stops, the people, the parking deck, the wind of the seasons, the stadium crowd and the errands.
- The march of the band (`tools/make_band.py`), the three songs of the singing contest and the five house bells (`tools/make_sing.py`). Our own tunes, written and played in code. No recording and no known tune was used.
- The Greek Row houses, their names, letters and crests, the band, its uniforms and the crowd pictures. All made up for this game. They stand for no real chapter.
- Downtown: the shops with their names and signs, the murals, the banners and the paw prints, drawn in code. The shop names are made up and stand for no real shop.
- The Renaissance fair, its people and its joust. The dance (`tools/make_fair.py`) and the notes of the paws (`tools/make_paw_sounds.py`) are our own, played in code.
- The start screen drawn in code.
- The two pictures of the opening story made with Google's Gemini image model.
- Icon picture and look sketches made with Google's Gemini image model. The icon was then resized and its ground settled to one color. The one color icon is cut from the same picture.
- First Friday: the people, the stalls, the poster and the six chalk drawings (`tools/make_chalk.py`), our own shapes. The slow tune of the three musicians and the sounds of the chalk (`tools/make_friday_tune.py`) are our own, played in code. No real artist, shop or sponsor is in it.
- The tunes somebody practices in the Music Building (`tools/make_practice.py`), the sounds of the baseball field (`tools/make_field_sounds.py`) and the crickets of the night (`tools/make_night_sounds.py`). Our own, made in code.

## Tools

- Godot Engine 4.7. https://godotengine.org (MIT licence)
