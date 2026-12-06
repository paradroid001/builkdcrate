# Ember Vault

A small ncurses console roguelike. Recover the four ember relics and
reach the exit while surviving the goblins.

The game uses ncurses for immediate, single-key input and in-place screen
updates. A terminal of at least 25 columns by 20 rows is required.

## Build

```sh
cmake -S . -B build
cmake --build build
```

## Play

```sh
./build/ember_vault
```

Use `W`, `A`, `S`, and `D`, or the arrow keys, to move or attack. Press `?` for
help and `Q` to quit. No Enter key is required.
Pass `--seed NUMBER` to reproduce a generated layout.
