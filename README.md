# EPIISOD Living: home access card prototype

A look-and-feel prototype of the home screen access card and its lock/unlock animation, in three versions, for iOS and Android.

- **v1** – pill button
- **v2** – large key circle with a door handle
- **v3** – monogram crest that traces, fills with metal and catches the light

Tap a card (or press Enter on it) to play: connecting, unlocked, then it relocks after 5 seconds. Use the controls at the top to switch iOS/Android, slow the animation down, or play all three at once.

## Running it

It is one static page with no build step. Open `index.html` in a browser, or serve the folder:

```bash
python3 -m http.server 4317
```

Then visit http://localhost:4317. Fonts (Albert Sans, Playfair Display) load from Google Fonts.

## Where things are

- `index.html`: markup, CSS and the small state machine (`data-state="idle | connecting | unlocked | locking"`). Timings are in the notes section at the bottom of the page and in the CSS.
- `assets/`: SVGs exported from the Figma file. A few are split from a single Figma layer so parts can move on their own (v1 arc, v2 door and handle, v3 outline).

Designs and animation frames come from the EPIISOD Working File in Figma (v1 441:4888, v2 441:4887, v3 441:5220).
